package main

import (
	"bytes"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"

	"golang.org/x/sys/windows"
)

func (l layout) stop() error {
	f, err := os.OpenFile(l.path("State", "stop"), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if os.IsExist(err) {
		return nil
	}
	if err != nil {
		return err
	}
	return f.Close()
}

func (l layout) launch(hidden bool) error {
	state := l.path("State")
	temp := l.path("State", "Temp")
	if err := os.MkdirAll(temp, 0700); err != nil {
		return err
	}
	for _, file := range []string{"stop", "app.port", "setup.port"} {
		if err := os.Remove(filepath.Join(state, file)); err != nil && !os.IsNotExist(err) {
			return err
		}
	}
	drive, release, err := alias(l.base)
	if err != nil {
		return err
	}
	defer release()
	pg := filepath.Join(drive, "Program", "pgsql")
	bin := filepath.Join(pg, "bin")
	system, err := windows.GetSystemDirectory()
	if err != nil {
		return err
	}
	root, err := windows.GetWindowsDirectory()
	if err != nil {
		return err
	}
	job, err := windows.CreateJobObject(nil, nil)
	if err != nil {
		return err
	}
	defer windows.CloseHandle(job)
	var limits windows.JOBOBJECT_EXTENDED_LIMIT_INFORMATION
	limits.BasicLimitInformation.LimitFlags = windows.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
	if _, err = windows.SetInformationJobObject(job, windows.JobObjectExtendedLimitInformation, uintptr(unsafe.Pointer(&limits)), uint32(unsafe.Sizeof(limits))); err != nil {
		return err
	}
	cmd := exec.Command(l.path("Program", "python", "python.exe"), "-I", "-B", "-X", "utf8", "-m", "app.installation.windows", state, filepath.Join(drive, "State"), bin)
	cmd.Dir = l.path("Program")
	dbTemp := filepath.Join(drive, "State", "Temp")
	cmd.Env = []string{"SystemRoot=" + root, "WINDIR=" + root, "ComSpec=" + filepath.Join(system, "cmd.exe"), "PATH=" + system + ";" + bin,
		"TEMP=" + dbTemp, "TMP=" + dbTemp, "APPDATA=" + temp, "LOCALAPPDATA=" + temp, "USERPROFILE=" + temp,
		"PROJ_NETWORK=OFF", "PROJ_DATA=" + filepath.Join(pg, "share", "contrib", "postgis-3.7", "proj")}
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: windows.CREATE_NO_WINDOW}
	var diagnostic bytes.Buffer
	cmd.Stderr = &diagnostic
	gate, err := cmd.StdinPipe()
	if err != nil {
		return err
	}
	defer gate.Close()
	if err = cmd.Start(); err != nil {
		return err
	}
	process, err := windows.OpenProcess(windows.PROCESS_SET_QUOTA|windows.PROCESS_TERMINATE, false, uint32(cmd.Process.Pid))
	if err == nil {
		err = windows.AssignProcessToJobObject(job, process)
		windows.CloseHandle(process)
	}
	if err != nil {
		cmd.Process.Kill()
		cmd.Wait()
		return errors.New("Windows could not supervise the local processes. Close other launchers and check desktop policy.")
	}
	_, err = io.WriteString(gate, "start\n")
	gate.Close()
	if err != nil {
		return err
	}
	done := make(chan error, 1)
	go func() {
		failure := cmd.Wait()
		if failure != nil {
			failure = errors.New("Workbench could not start or stop cleanly. Verify the runtime and paired backup. Retry setup to repair the program.")
			msg := strings.TrimSpace(diagnostic.String())
			if strings.HasPrefix(msg, "Workbench: ") && !strings.ContainsAny(msg, "\r\n") && len(msg) < 320 {
				failure = errors.New(msg)
			}
		}
		done <- failure
	}()
	if hidden {
		return <-done
	}
	return l.window(done)
}
