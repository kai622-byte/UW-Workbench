package main

import (
	"errors"
	"os"
	"runtime"
	"strconv"
	"strings"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
)

var user32 = windows.NewLazySystemDLL("user32.dll")
var send = user32.NewProc("SendMessageW")
var create = user32.NewProc("CreateWindowExW")

const (
	openPage  = 101
	firstCode = 102
	adminCode = 103
	stopApp   = 104
	wmCommand = 0x111
	wmClose   = 0x10
	wmSetText = 0xc
)

func label(handle uintptr, value string) {
	send.Call(handle, wmSetText, 0, uintptr(unsafe.Pointer(wide(value))))
}

func (l layout) window(done <-chan error) error {
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	if windows.CoInitializeEx(0, windows.COINIT_APARTMENTTHREADED) == nil {
		defer windows.CoUninitialize()
	}
	var instance windows.Handle
	if err := windows.GetModuleHandleEx(2, nil, &instance); err != nil {
		return err
	}
	var handle func(uintptr, uintptr)
	def := user32.NewProc("DefWindowProcW")
	proc := windows.NewCallback(func(h, msg, w, p uintptr) uintptr {
		if handle != nil && (msg == wmClose || msg == wmCommand) {
			handle(msg, w)
			return 0
		}
		result, _, _ := def.Call(h, msg, w, p)
		return result
	})
	// The window class layout is WNDCLASSW from winuser.h.
	type windowClass struct {
		style                   uint32
		callback                uintptr
		classExtra, windowExtra int32
		instance                windows.Handle
		icon, cursor, brush     uintptr
		menu, name              *uint16
	}
	cursor, _, _ := user32.NewProc("LoadCursorW").Call(0, 32512)
	class := windowClass{callback: proc, instance: instance, cursor: cursor, brush: 16, name: wide("UWPreviewWindow")}
	atom, _, _ := user32.NewProc("RegisterClassW").Call(uintptr(unsafe.Pointer(&class)))
	if atom == 0 {
		return errors.New("Unable to register the launcher window.")
	}
	const position = 0x80000000
	hwnd, _, _ := create.Call(0, atom, uintptr(unsafe.Pointer(wide(product))), 0xca0000, position, position, 546, 258, 0, 0, uintptr(instance), 0)
	if hwnd == 0 {
		return errors.New("Cannot open the Workbench launcher on this desktop.")
	}
	defer user32.NewProc("DestroyWindow").Call(hwnd)
	control := func(class, text string, style, x, y, w, h, id uintptr) uintptr {
		child, _, _ := create.Call(0, uintptr(unsafe.Pointer(wide(class))), uintptr(unsafe.Pointer(wide(text))), 0x50000000|style, x, y, w, h, hwnd, id, 0, 0)
		font, _, _ := windows.NewLazySystemDLL("gdi32.dll").NewProc("GetStockObject").Call(17)
		send.Call(child, 0x30, font, 1)
		return child
	}
	status := control("STATIC", "Checking local files. Keep this window open while you work.", 0, 16, 14, 490, 40, 0)
	open := control("BUTTON", "Open browser", 0x10000, 16, 58, 124, 32, openPage)
	first := control("BUTTON", "Setup code", 0x10000, 148, 58, 172, 32, firstCode)
	admin := control("BUTTON", "Administrator code", 0x10000, 328, 58, 180, 32, adminCode)
	proof := control("EDIT", "", 0x810880, 16, 102, 492, 26, 0)
	control("STATIC", "Select a code above, then press Ctrl+C.\r\nUse invented information only.", 0, 16, 148, 322, 50, 0)
	stop := control("BUTTON", "Stop Workbench", 0x10000, 345, 150, 163, 36, stopApp)
	if status == 0 || open == 0 || first == 0 || admin == 0 || proof == 0 || stop == 0 {
		return errors.New("Launcher controls unavailable. Check the desktop session.")
	}
	enable := func(h uintptr, on bool) {
		var enabled uintptr
		if on {
			enabled = 1
		}
		user32.NewProc("EnableWindow").Call(h, enabled)
	}
	var origin, phase string
	var deadline, hideCode time.Time
	stopping := false
	visit := func() {
		if origin != "" && windows.ShellExecute(0, wide("open"), wide(origin), nil, nil, 1) != nil {
			label(status, "Open "+origin+" in your web browser.")
		}
	}
	show := func(name string) {
		if origin == "" || time.Now().After(deadline) {
			return
		}
		code, err := os.ReadFile(l.path("State", name+".code"))
		if err != nil {
			return
		}
		label(proof, strings.TrimSpace(string(code)))
		hideCode = time.Now().Add(45 * time.Second)
		user32.NewProc("SetFocus").Call(proof)
		send.Call(proof, 0xb1, 0, ^uintptr(0))
	}
	closeApp := func() {
		if err := l.stop(); err != nil {
			message("Stop request failed. Check access to State.", windows.MB_ICONERROR)
			return
		}
		stopping = true
		for _, h := range []uintptr{open, first, admin, stop} {
			enable(h, false)
		}
		label(proof, "")
		label(status, "Stopping Workbench and the local database. Please wait.")
	}
	handle = func(msg, w uintptr) {
		if msg == wmClose {
			closeApp()
			return
		}
		if msg == wmCommand && !stopping {
			switch w & 0xffff {
			case stopApp:
				closeApp()
			case openPage:
				visit()
			case firstCode:
				if phase == "setup" {
					show("setup")
				} else {
					show("underwriter")
				}
			case adminCode:
				show("administrator")
			}
			return
		}
	}
	for _, h := range []uintptr{open, first, admin} {
		enable(h, false)
	}
	user32.NewProc("ShowWindow").Call(hwnd, 5)
	refresh := func() {
		if stopping {
			return
		}
		next, address := "", ""
		for _, name := range []string{"app", "setup"} {
			if data, err := os.ReadFile(l.path("State", name+".port")); err == nil {
				port, err := strconv.ParseUint(string(data), 10, 16)
				if err == nil && port != 0 {
					next, address = name, "http://127.0.0.1:"+strconv.Itoa(int(port))+"/"
					break
				}
			}
		}
		if !hideCode.IsZero() && time.Now().After(hideCode) {
			label(proof, "")
			hideCode = time.Time{}
		}
		if phase == next {
			if phase != "" && !deadline.IsZero() && time.Now().After(deadline) {
				deadline = time.Time{}
				label(status, "The codes expired. Stop Workbench and open it again for fresh codes.")
				label(proof, "")
				enable(first, false)
				enable(admin, false)
			}
			return
		}
		phase, origin = next, address
		deadline = time.Now().Add(15 * time.Minute)
		label(proof, "")
		enable(open, phase != "")
		enable(first, phase != "")
		enable(admin, phase == "app")
		switch phase {
		case "setup":
			label(status, "Setup is ready. Use the one-time setup code within 15 minutes.")
		case "app":
			label(first, "Underwriter code")
			label(status, "Workbench is ready. Use a one-time sign-in code within 15 minutes.")
		default:
			label(status, "Checking the private database and original files. Please wait.")
		}
		visit()
	}
	peek, translate, dispatch, dialog := user32.NewProc("PeekMessageW"), user32.NewProc("TranslateMessage"), user32.NewProc("DispatchMessageW"), user32.NewProc("IsDialogMessageW")
	var msg [6]uintptr // MSG on AMD64

	tick := time.NewTicker(250 * time.Millisecond)
	defer tick.Stop()
	for {
		select {
		case err := <-done:
			return err
		case <-tick.C:
			refresh()
		default:
		}
		found, _, _ := peek.Call(uintptr(unsafe.Pointer(&msg)), 0, 0, 0, 1)
		if found == 0 {
			time.Sleep(20 * time.Millisecond)
			continue
		}
		if used, _, _ := dialog.Call(hwnd, uintptr(unsafe.Pointer(&msg))); used == 0 {
			translate.Call(uintptr(unsafe.Pointer(&msg)))
			dispatch.Call(uintptr(unsafe.Pointer(&msg)))
		}
	}
}
