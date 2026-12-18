package main

import (
	"archive/zip"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

const product = "UW Workbench Preview"
const build = 3
const version = "1.0.0-preview.3"

var damaged = errors.New("Unexpected or damaged program files. Verify the setup checksum and reinstall. Keep State.")
var newer = errors.New("A newer build is installed or has used these stores. Use that build or a later release.")

type manifest struct {
	Product string            `json:"product"`
	Build   int               `json:"build"`
	Files   map[string]string `json:"sha256"`
}

type layout struct{ base string }

func (l layout) path(parts ...string) string { return filepath.Join(l.base, filepath.Join(parts...)) }

func validPath(name string) bool {
	if !fs.ValidPath(name) || !filepath.IsLocal(name) || strings.ContainsAny(name, "\\:*?\"<>|") {
		return false
	}
	for _, part := range strings.Split(name, "/") {
		if strings.HasSuffix(part, ".") || strings.HasSuffix(part, " ") {
			return false
		}
		base, _, _ := strings.Cut(strings.ToUpper(part), ".")
		switch base {
		case "CON", "PRN", "AUX", "NUL":
			return false
		}
		if len(base) == 4 && (base[:3] == "LPT" || base[:3] == "COM") && base[3] >= '0' && base[3] <= '9' {
			return false
		}
	}
	return true
}

func matches(reader io.Reader, expected string) bool {
	h := sha256.New()
	_, err := io.Copy(h, reader)
	return err == nil && fmt.Sprintf("%x", h.Sum(nil)) == expected
}

func unpack(entry *zip.File, name string) error {
	if err := os.MkdirAll(filepath.Dir(name), 0700); err != nil {
		return err
	}
	src, err := entry.Open()
	if err != nil {
		return err
	}
	defer src.Close()
	// Publish the file list before any other entry so recovery can distinguish
	// a partially extracted build from unrelated files.
	if entry.Name == "manifest.json" {
		tmp, err := os.CreateTemp(filepath.Dir(filepath.Dir(name)), "manifest-*.tmp")
		if err != nil {
			return err
		}
		defer os.Remove(tmp.Name())
		_, err = io.Copy(tmp, src)
		if err = errors.Join(err, tmp.Close()); err != nil {
			return err
		}
		return os.Rename(tmp.Name(), name)
	}
	dst, err := os.OpenFile(name, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	_, err = io.Copy(dst, src)
	return errors.Join(err, dst.Close())
}

func extract(reader io.ReaderAt, size int64, digest, dir string) error {
	if !matches(io.NewSectionReader(reader, 0, size), digest) {
		return damaged
	}
	archive, err := zip.NewReader(reader, size)
	if err != nil {
		return damaged
	}
	seen := make(map[string]bool)
	for _, entry := range archive.File {
		key := strings.ToUpper(entry.Name)
		if !validPath(entry.Name) || !entry.Mode().IsRegular() || seen[key] {
			return damaged
		}
		seen[key] = true
		if err := unpack(entry, filepath.Join(dir, filepath.FromSlash(entry.Name))); err != nil {
			return err
		}
	}
	return nil
}

// A repair may replace missing or corrupt files. It must never remove user additions.
func inspect(dir string, verify bool) (manifest, error) {
	var m manifest
	data, err := os.ReadFile(filepath.Join(dir, "manifest.json"))
	if err != nil || json.Unmarshal(data, &m) != nil || m.Product != product || m.Build <= 0 || m.Files["Workbench.exe"] == "" {
		return m, damaged
	}
	count := 0
	err = filepath.WalkDir(dir, func(path string, d fs.DirEntry, e error) error {
		if e != nil {
			return e
		}
		if d.Type()&os.ModeSymlink != 0 {
			return damaged
		}
		if d.IsDir() {
			return nil
		}
		if !d.Type().IsRegular() {
			return damaged
		}
		name, err := filepath.Rel(dir, path)
		if err != nil {
			return err
		}
		if name == "manifest.json" {
			return nil
		}
		expected := m.Files[filepath.ToSlash(name)]
		if expected == "" {
			return damaged
		}
		if verify {
			f, err := os.Open(path)
			if err != nil {
				return err
			}
			defer f.Close()
			if !matches(f, expected) {
				return damaged
			}
		}
		count++
		return nil
	})
	if verify && len(m.Files) != count {
		return m, damaged
	}
	return m, err
}

func present(path string) bool {
	_, err := os.Lstat(path)
	return !os.IsNotExist(err)
}

func (l layout) accept(candidate int) error {
	floor, err := os.ReadFile(l.path("build"))
	if err == nil {
		n, e := strconv.Atoi(string(floor))
		if e != nil || n < 1 {
			return damaged
		}
		if candidate < n {
			return newer
		}
	} else if !os.IsNotExist(err) {
		return err
	}
	for _, name := range []string{"Program", "Previous"} {
		if present(l.path(name)) {
			m, err := inspect(l.path(name), false)
			if err != nil {
				return err
			}
			if candidate < m.Build {
				return newer
			}
		}
	}
	return nil
}

// Keep the inventory until the last file is gone. A sharing violation or
// interruption can then be retried without treating unknown files as ours.
func removeOwned(dir string) error {
	if !present(dir) {
		return nil
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return err
	}
	if len(entries) == 0 {
		return os.Remove(dir)
	}
	if _, err := inspect(dir, false); err != nil {
		return err
	}
	for _, entry := range entries {
		if entry.Name() != "manifest.json" {
			if err := os.RemoveAll(filepath.Join(dir, entry.Name())); err != nil {
				return err
			}
		}
	}
	if err := os.Remove(filepath.Join(dir, "manifest.json")); err != nil {
		return err
	}
	return os.Remove(dir)
}

func (l layout) recover() error {
	if err := l.accept(build); err != nil {
		return err
	}
	old, active := l.path("Previous"), l.path("Program")
	if present(old) {
		if !present(active) {
			if err := os.Rename(old, active); err != nil {
				return err
			}
		} else {
			if _, err := inspect(active, true); err != nil {
				return err
			}
			if err := removeOwned(old); err != nil {
				return err
			}
		}
	}
	return removeOwned(l.path("Staging"))
}

func (l layout) activate(register func() error) error {
	stage, active, old := l.path("Staging"), l.path("Program"), l.path("Previous")
	if m, err := inspect(stage, true); err != nil || m.Build != build {
		return damaged
	}
	if err := l.accept(build); err != nil {
		return err
	}
	if present(active) {
		if err := os.Rename(active, old); err != nil {
			return err
		}
	}
	err := os.Rename(stage, active)
	if err == nil {
		err = register()
		if err == nil {
			err = os.WriteFile(l.path("build.new"), []byte(strconv.Itoa(build)), 0600)
		}
		if err == nil {
			err = os.Rename(l.path("build.new"), l.path("build"))
		}
		if err == nil {
			return removeOwned(old)
		}
		if rollback := os.Rename(active, stage); rollback != nil {
			return errors.Join(err, rollback)
		}
	}
	if present(old) {
		return errors.Join(err, os.Rename(old, active))
	}
	return err
}

func (l layout) removeProgram() error {
	if err := l.accept(build); err != nil {
		return err
	}
	if err := os.Rename(l.path("Program"), l.path("Staging")); err != nil {
		return err
	}
	return removeOwned(l.path("Staging"))
}
