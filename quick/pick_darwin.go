package main

import (
	"os/exec"
	"strings"
)

func pick() (string, error) {
	cmd := exec.Command("/usr/bin/osascript", "-e", `try
 set sourceFolder to choose folder with prompt "选择包含 50 个 WAV 的文件夹"
 return POSIX path of sourceFolder
on error number -128
 return ""
end try`)
	b, err := cmd.Output()
	return strings.TrimSuffix(string(b), "\n"), err
}
func reveal(path string) { _ = exec.Command("/usr/bin/open", path).Run() }
