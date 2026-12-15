package main

import (
	"errors"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
	"unsafe"

	"golang.org/x/sys/windows"
)

var privacy = errors.New("Use an unshared local NTFS profile. Check ownership, inherited access and folder redirects before retrying.")
var busy = errors.New("Workbench is busy. Stop it in the launcher and close other setup windows first.")

func wide(s string) *uint16 { return windows.StringToUTF16Ptr(s) }

func location() (layout, *windows.SID, error) {
	var process, machine uint16
	var fsName [32]uint16
	token := windows.GetCurrentProcessToken()
	v := windows.RtlGetVersion()
	if v.BuildNumber < 22000 || v.ProductType != 1 || windows.IsWow64Process2(windows.CurrentProcess(), &process, &machine) != nil || machine != 0x8664 {
		return layout{}, nil, errors.New("Use a Windows 11 x64 PC.")
	}
	if token.IsElevated() {
		return layout{}, nil, errors.New("Run from a standard user desktop. Close the elevated window.")
	}
	user, err := token.GetTokenUser()
	if err != nil {
		return layout{}, nil, privacy
	}
	dir, err := windows.KnownFolderPath(windows.FOLDERID_LocalAppData, 0)
	root := filepath.VolumeName(dir) + "\\"
	if err != nil || len(root) != 3 || windows.GetDriveType(wide(root)) != windows.DRIVE_FIXED ||
		windows.GetVolumeInformation(wide(root), nil, 0, nil, nil, nil, &fsName[0], uint32(len(fsName))) != nil || windows.UTF16ToString(fsName[:]) != "NTFS" {
		return layout{}, nil, privacy
	}
	for parent := dir; parent != filepath.Dir(parent); parent = filepath.Dir(parent) {
		if !direct(parent) {
			return layout{}, nil, privacy
		}
	}
	base := filepath.Join(dir, product)
	if len(windows.StringToUTF16(base)) > 100 {
		return layout{}, nil, errors.New("Use a shorter local profile path. The preview folder must be under 100 UTF-16 characters.")
	}
	return layout{base}, user.User.Sid, nil
}

func attributes(path string) (uint32, bool) {
	attrs, err := windows.GetFileAttributes(wide(path))
	return attrs, err == nil && attrs&windows.FILE_ATTRIBUTE_REPARSE_POINT == 0
}

func direct(path string) bool {
	_, ok := attributes(path)
	return ok
}

func private(path string, sid *windows.SID, root bool) error {
	attrs, directPath := attributes(path)
	if !directPath {
		return privacy
	}
	sd, err := windows.GetNamedSecurityInfo(path, windows.SE_FILE_OBJECT, windows.OWNER_SECURITY_INFORMATION|windows.DACL_SECURITY_INFORMATION)
	if err != nil {
		return privacy
	}
	owner, _, err := sd.Owner()
	if err != nil || owner == nil || !owner.Equals(sid) {
		return privacy
	}
	acl, _, err := sd.DACL()
	if err != nil || acl == nil || acl.AceCount != 1 {
		return privacy
	}
	var ace *windows.ACCESS_ALLOWED_ACE
	if windows.GetAce(acl, 0, &ace) != nil || ace.Header.AceType != windows.ACCESS_ALLOWED_ACE_TYPE ||
		!sid.Equals((*windows.SID)(unsafe.Pointer(&ace.SidStart))) || ace.Mask&0x1f01ff != 0x1f01ff {
		return privacy
	}
	const inherit = windows.OBJECT_INHERIT_ACE | windows.CONTAINER_INHERIT_ACE
	inherits := ace.Header.AceFlags&inherit == inherit && ace.Header.AceFlags&windows.NO_PROPAGATE_INHERIT_ACE == 0
	if attrs&windows.FILE_ATTRIBUTE_DIRECTORY != 0 && !inherits {
		return privacy
	}
	if root {
		flags, _, err := sd.Control()
		if err != nil || flags&windows.SE_DACL_PROTECTED == 0 {
			return privacy
		}
	}
	return nil
}

func (l layout) prepare(sid *windows.SID, install bool) error {
	if install && !present(l.base) {
		sd, err := windows.SecurityDescriptorFromString("D:P(A;OICI;FA;;;" + sid.String() + ")")
		if err != nil {
			return privacy
		}
		sa := windows.SecurityAttributes{SecurityDescriptor: sd}
		sa.Length = uint32(unsafe.Sizeof(sa))
		if err = windows.CreateDirectory(wide(l.base), &sa); err != nil {
			return err
		}
	}
	if err := private(l.base, sid, true); err != nil {
		return err
	}
	marker := l.path(".uw-preview")
	if install && !present(marker) {
		entries, err := os.ReadDir(l.base)
		if err != nil || len(entries) != 0 {
			return privacy
		}
		if err := os.WriteFile(marker, []byte(product), 0600); err != nil {
			return err
		}
	}
	if private(marker, sid, false) != nil {
		return privacy
	}
	data, err := os.ReadFile(marker)
	if err != nil || string(data) != product {
		return privacy
	}
	return os.Chdir(l.base)
}

func (l layout) lock() (windows.Handle, error) {
	name := l.path("in-use")
	if present(name) && !direct(name) {
		return 0, privacy
	}
	handle, err := windows.CreateFile(wide(name), windows.GENERIC_WRITE, 0, nil, windows.OPEN_ALWAYS, windows.FILE_FLAG_OPEN_REPARSE_POINT, 0)
	if err != nil {
		return 0, busy
	}
	return handle, nil
}

func (l layout) checkAccess(sid *windows.SID) error {
	return filepath.WalkDir(l.base, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return privacy
		}
		if path == l.path("in-use") {
			return nil
		}
		return private(path, sid, path == l.base)
	})
}

func runtimeReady(dir string) error {
	for _, name := range []string{"msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"} {
		h, err := windows.LoadLibraryEx(name, 0, windows.LOAD_LIBRARY_SEARCH_SYSTEM32)
		if err != nil {
			return errors.New("Ask IT for Microsoft's current Visual C++ v14 x64 Redistributable. Retry setup once it is installed.")
		}
		windows.FreeLibrary(h)
	}
	var available uint64
	if windows.GetDiskFreeSpaceEx(wide(dir), &available, nil, nil) != nil || available < 2<<30 {
		return errors.New("Free at least 2 GiB on the profile drive and retry.")
	}
	return nil
}

// Only the database sees this transient per-logon drive. Its command-line tools
// also invoke one another through the Windows command processor.
func alias(dir string) (string, func(), error) {
	define := windows.NewLazySystemDLL("kernel32.dll").NewProc("DefineDosDeviceW")
	mask, err := windows.GetLogicalDrives()
	if err != nil {
		return "", nil, err
	}
	for i := 25; i >= 3; i-- {
		if mask&(1<<i) != 0 {
			continue
		}
		letter := string(rune('A'+i)) + ":"
		target := "\\??\\" + strings.TrimSuffix(dir, "\\")
		set := func(flags uintptr) bool {
			ok, _, _ := define.Call(flags, uintptr(unsafe.Pointer(wide(letter))), uintptr(unsafe.Pointer(wide(target))))
			return ok != 0
		}
		const rawLocal = 1 | 8
		const removeExact = 2 | 4
		if set(rawLocal) {
			undo := func() { set(rawLocal | removeExact) }
			mapped, e := os.Stat(letter + "\\")
			actual, e2 := os.Stat(dir)
			if e == nil && e2 == nil && os.SameFile(mapped, actual) {
				return letter + "\\", undo, nil
			}
			undo()
		}
	}
	return "", nil, errors.New("Workbench needs a free temporary drive letter in this sign-in session. Sign out and retry.")
}
