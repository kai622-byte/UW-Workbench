package main

import (
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

var payloadHash, payloadSize string

const uninstallKey = `Software\Microsoft\Windows\CurrentVersion\Uninstall\UWWorkbenchPreview`

var conflict = errors.New("The Start menu shortcut or Installed Apps entry belongs to another installation. Resolve the conflict and retry.")

func message(text string, kind uint32) int32 {
	answer, _ := windows.MessageBox(0, wide(text), wide(product+" "+version), kind)
	return answer
}

func shell(script string, env ...string) (*exec.Cmd, error) {
	system, err := windows.GetSystemDirectory()
	if err != nil {
		return nil, err
	}
	cmd := exec.Command(filepath.Join(system, `WindowsPowerShell\v1.0\powershell.exe`), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script)
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: windows.CREATE_NO_WINDOW}
	cmd.Env = append(os.Environ(), env...)
	return cmd, nil
}

func (l layout) shortcut(mode string) error {
	programs, err := windows.KnownFolderPath(windows.FOLDERID_Programs, 0)
	if err != nil {
		return err
	}
	link := filepath.Join(programs, product+".lnk")
	if present(link) && !direct(link) {
		return conflict
	}
	cmd, err := shell(`
$ErrorActionPreference = 'Stop'
$p = $env:UW_LINK
$exists = Test-Path -LiteralPath $p
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p)
if ($exists -and ($s.TargetPath -ne $env:UW_EXE -or $s.Arguments)) { exit 2 }
if ($env:UW_ACTION -eq 'install') {
  $s.TargetPath = $env:UW_EXE
  $s.WorkingDirectory = $env:UW_ROOT
  $s.Save()
  if (!(Test-Path -LiteralPath $p)) { exit 1 }
}
if ($env:UW_ACTION -eq 'remove' -and $exists) { Remove-Item -LiteralPath $p }
`, "UW_LINK="+link, "UW_EXE="+l.path("Program", "Workbench.exe"), "UW_ROOT="+l.base, "UW_ACTION="+mode)
	if err != nil {
		return err
	}
	if err = cmd.Run(); err != nil {
		if cmd.ProcessState != nil && cmd.ProcessState.ExitCode() == 2 {
			return conflict
		}
		return errors.New("Check access to your Start menu and Windows PowerShell shortcut automation with IT. Retry setup.")
	}
	return nil
}

func (l layout) register(mode string) error {
	key, err := registry.OpenKey(registry.CURRENT_USER, uninstallKey, registry.QUERY_VALUE)
	exists := err == nil
	if exists {
		location, _, e := key.GetStringValue("InstallLocation")
		key.Close()
		if e != nil || !strings.EqualFold(location, l.path("Program")) {
			return conflict
		}
	} else if !errors.Is(err, registry.ErrNotExist) {
		return err
	}
	if err := l.shortcut(mode); err != nil {
		return err
	}
	if mode == "remove" && exists {
		return registry.DeleteKey(registry.CURRENT_USER, uninstallKey)
	}
	if mode != "install" {
		return nil
	}
	key, _, err = registry.CreateKey(registry.CURRENT_USER, uninstallKey, registry.SET_VALUE)
	if err != nil {
		return err
	}
	defer key.Close()
	if err := key.SetStringValue("InstallLocation", l.path("Program")); err != nil {
		return err
	}
	exe := l.path("Program", "Workbench.exe")
	command := `"` + exe + `" --uninstall`
	for name, value := range map[string]string{
		"DisplayName": product, "DisplayVersion": version, "DisplayIcon": exe,
		"UninstallString": command, "QuietUninstallString": command + " --silent",
	} {
		if err := key.SetStringValue(name, value); err != nil {
			return err
		}
	}
	if err := key.SetDWordValue("NoRepair", 1); err != nil {
		return err
	}
	return key.SetDWordValue("NoModify", 1)
}

func (l layout) install(exe string) error {
	if err := l.register("check"); err != nil {
		return err
	}
	f, err := os.Open(exe)
	if err != nil {
		return err
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil {
		return err
	}
	n, err := strconv.ParseInt(payloadSize, 10, 64)
	if err != nil || n <= 0 || n >= info.Size() {
		return damaged
	}
	stage := l.path("Staging")
	if err := os.Mkdir(stage, 0700); err != nil {
		return err
	}
	if err := extract(io.NewSectionReader(f, info.Size()-n, n), n, payloadHash, stage); err != nil {
		return err
	}
	return l.activate(func() error { return l.register("install") })
}

func (l layout) uninstall(exe string) error {
	if err := l.register("check"); err != nil {
		return err
	}
	if _, err := inspect(l.path("Program"), true); err != nil {
		return err
	}
	// Windows retains the running image until exit. Only this private copy is
	// left to the waiting helper, never the program tree or user state.
	tmp := l.path("uninstalling.exe")
	cmd, err := shell(`
Wait-Process -Id ([int]$env:UW_PARENT) -Timeout 300 -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $env:UW_IMAGE -ErrorAction SilentlyContinue
`, "UW_IMAGE="+tmp, "UW_PARENT="+strconv.Itoa(os.Getpid()))
	if err != nil {
		return err
	}
	if err := os.Rename(exe, tmp); err != nil {
		return err
	}
	if err := cmd.Start(); err != nil {
		return errors.Join(err, os.Rename(tmp, exe))
	}
	if err := l.register("remove"); err != nil {
		return errors.Join(err, os.Rename(tmp, exe))
	}
	return l.removeProgram()
}

func run(action string, silent bool) error {
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	setup := payloadHash != ""
	if action != "" && (setup || (action != "--stop" && action != "--uninstall" && action != "--no-browser")) {
		return errors.New("Unknown option. Check the Windows guide.")
	}
	l, sid, err := location()
	if err != nil {
		return err
	}
	if !setup && !strings.EqualFold(exe, l.path("Program", "Workbench.exe")) {
		return damaged
	}
	if !silent && (setup || action == "--uninstall") {
		prompt := "Install or repair " + product + " for your account?\n\nUse invented data only. The app and its private database run on this PC.\n\n" + l.base
		if !setup {
			prompt = "Remove " + product + "? Your private configuration, database and original files will remain in State."
		}
		if message(prompt, windows.MB_YESNO|windows.MB_ICONQUESTION) != 6 {
			return nil
		}
	}
	if err := l.prepare(sid, setup); err != nil {
		return err
	}
	if action == "--stop" {
		if private(l.path("State"), sid, false) != nil {
			return privacy
		}
		return l.stop()
	}
	lock, err := l.lock()
	if err != nil {
		return err
	}
	defer windows.CloseHandle(lock)
	if err := l.checkAccess(sid); err != nil {
		return err
	}
	if err := l.recover(); err != nil {
		return err
	}
	if action == "--uninstall" {
		return l.uninstall(exe)
	}
	if err := runtimeReady(l.base); err != nil {
		return err
	}
	if setup {
		if err := l.install(exe); err != nil {
			return err
		}
		if !silent {
			message("Installed. Open UW Workbench Preview from Start. Keep the launcher open during setup and while working.\n\nRemove the program in Settings under Installed apps.", windows.MB_OK)
		}
		return nil
	}
	if m, err := inspect(l.path("Program"), true); err != nil || m.Build != build {
		return damaged
	}
	return l.launch(action == "--no-browser")
}

func main() {
	action := ""
	silent := false
	for _, arg := range os.Args[1:] {
		switch {
		case arg == "--silent":
			silent = true
		case action == "":
			action = arg
		default:
			action = "invalid"
		}
	}
	if err := run(action, silent || action == "--no-browser" || action == "--stop"); err != nil {
		if !silent && action != "--no-browser" && action != "--stop" {
			message(err.Error(), windows.MB_ICONERROR)
		}
		switch {
		case errors.Is(err, busy):
			os.Exit(2)
		case errors.Is(err, privacy):
			os.Exit(3)
		case errors.Is(err, newer):
			os.Exit(4)
		case errors.Is(err, damaged):
			os.Exit(5)
		case errors.Is(err, conflict):
			os.Exit(6)
		}
		os.Exit(1)
	}
}
