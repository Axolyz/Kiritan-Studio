package main

import (
	"fmt"
	"os/exec"
	"runtime"
	"syscall"
	"unsafe"
)

type browseInfo struct {
	owner, root     uintptr
	display, title  *uint16
	flags           uint32
	callback, param uintptr
	image           int32
}

func pick() (string, error) {
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	ole := syscall.NewLazyDLL("ole32.dll")
	shell := syscall.NewLazyDLL("shell32.dll")
	hr, _, _ := ole.NewProc("OleInitialize").Call(0)
	if int32(hr) < 0 {
		return "", fmt.Errorf("OleInitialize")
	}
	defer ole.NewProc("OleUninitialize").Call()
	title, _ := syscall.UTF16PtrFromString("选择包含 50 个 WAV 的文件夹")
	var display, path [260]uint16
	bi := browseInfo{display: &display[0], title: title, flags: 0x41}
	id, _, _ := shell.NewProc("SHBrowseForFolderW").Call(uintptr(unsafe.Pointer(&bi)))
	runtime.KeepAlive(bi)
	if id == 0 {
		return "", nil
	}
	defer ole.NewProc("CoTaskMemFree").Call(id)
	ok, _, _ := shell.NewProc("SHGetPathFromIDListW").Call(id, uintptr(unsafe.Pointer(&path[0])))
	if ok == 0 {
		return "", fmt.Errorf("SHGetPathFromIDListW")
	}
	return syscall.UTF16ToString(path[:]), nil
}
func reveal(path string) { _ = exec.Command("explorer.exe", path).Start() }
