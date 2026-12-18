package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"testing"
)

func packageBytes(t *testing.T, names ...string) ([]byte, string) {
	t.Helper()
	var b bytes.Buffer
	w := zip.NewWriter(&b)
	for _, name := range names {
		f, err := w.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err = f.Write([]byte("sample")); err != nil {
			t.Fatal(err)
		}
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	return b.Bytes(), fmt.Sprintf("%x", sha256.Sum256(b.Bytes()))
}

func TestRejectPayload(t *testing.T) {
	for _, name := range []string{"../bad", "c:/test", "api/a:stream", "api/a.", "\\bad", "api/../outside", "api/nul.txt", "API/x"} {
		data, hash := packageBytes(t, "api/x", name)
		if extract(bytes.NewReader(data), int64(len(data)), hash, t.TempDir()) == nil {
			t.Errorf("accepted %q", name)
		}
	}
	data, hash := packageBytes(t, "api/app.py")
	dir := t.TempDir()
	if err := extract(bytes.NewReader(data), int64(len(data)), hash, dir); err != nil {
		t.Fatal(err)
	}
	data[20] ^= 1
	if extract(bytes.NewReader(data), int64(len(data)), hash, t.TempDir()) == nil {
		t.Fatal("accepted corrupt payload")
	}
}

func sample(t *testing.T, dir string, n int) {
	t.Helper()
	if err := os.MkdirAll(dir, 0700); err != nil {
		t.Fatal(err)
	}
	value := []byte(fmt.Sprint(n))
	hashes := map[string]string{"Workbench.exe": fmt.Sprintf("%x", sha256.Sum256(value))}
	data, err := json.Marshal(manifest{Product: product, Build: n, Files: hashes})
	if err != nil {
		t.Fatal(err)
	}
	for name, content := range map[string][]byte{"Workbench.exe": value, "manifest.json": data} {
		if err := os.WriteFile(filepath.Join(dir, name), content, 0600); err != nil {
			t.Fatal(err)
		}
	}
}

func TestManifest(t *testing.T) {
	dir := t.TempDir()
	sample(t, dir, build)
	if _, err := inspect(dir, true); err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{"extra.dll", "Workbench.exe"} {
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, []byte("corrupt"), 0600); err != nil {
			t.Fatal(err)
		}
		if _, err := inspect(dir, true); err == nil {
			t.Fatal("accepted " + name)
		}
		if err := os.Remove(path); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := inspect(dir, true); err == nil {
		t.Fatal("accepted incomplete install")
	}
}

func TestReplacement(t *testing.T) {
	l := layout{t.TempDir()}
	sample(t, l.path("Previous"), build-1)
	sample(t, l.path("Staging"), build)
	if err := os.Mkdir(l.path("State"), 0700); err != nil {
		t.Fatal(err)
	}
	marker := l.path("State", "keep")
	if err := os.WriteFile(marker, []byte("user"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := l.recover(); err != nil {
		t.Fatal(err)
	}
	if old, err := inspect(l.path("Program"), true); err != nil || old.Build != build-1 {
		t.Fatal("lost previous program")
	}
	sample(t, l.path("Staging"), build)
	refused := errors.New("registration failed")
	if !errors.Is(l.activate(func() error { return refused }), refused) {
		t.Fatal("missed failure")
	}
	if old, err := inspect(l.path("Program"), true); err != nil || old.Build != build-1 {
		t.Fatal("rollback failed")
	}
	if err := l.recover(); err != nil {
		t.Fatal(err)
	}
	sample(t, l.path("Staging"), build)
	if err := l.activate(func() error { return nil }); err != nil {
		t.Fatal(err)
	}
	if next, err := inspect(l.path("Program"), true); err != nil || next.Build != build {
		t.Fatal("activation failed")
	}
	if err := l.removeProgram(); err != nil {
		t.Fatal(err)
	}
	if b, err := os.ReadFile(marker); err != nil || string(b) != "user" {
		t.Fatal("changed state")
	}
	if err := l.accept(build - 1); err == nil {
		t.Fatal("downgrade accepted after removal")
	}
	if err := l.accept(build); err != nil {
		t.Fatal(err)
	}
	sample(t, l.path("Program"), build+1)
	if err := l.accept(build); err == nil {
		t.Fatal("downgrade accepted")
	}
}

func TestRecoveryLeavesUnknownStagingFilesAlone(t *testing.T) {
	l := layout{t.TempDir()}
	if err := os.Mkdir(l.path("Staging"), 0700); err != nil {
		t.Fatal(err)
	}
	name := l.path("Staging", "unrelated.txt")
	if err := os.WriteFile(name, []byte("keep"), 0600); err != nil {
		t.Fatal(err)
	}
	if l.recover() == nil || !present(name) {
		t.Fatal("removed unowned staging files")
	}
}
