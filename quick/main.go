package main

import (
	"archive/zip"
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

var kitDigest string

func run(root, input, out string) error {
	if _, err := os.Lstat(out); !os.IsNotExist(err) {
		return fmt.Errorf("请移走已有的 output，或使用尚不存在的输出路径。不会覆盖 %s", out)
	}
	data, err := os.ReadFile(filepath.Join(root, "Studio.kit"))
	if err != nil {
		return err
	}
	if digest(data) != kitDigest {
		return fmt.Errorf("Studio.kit 校验失败，请重新解压完整安装包")
	}
	z, err := zip.NewReader(bytes.NewReader(data), int64(len(data)))
	if err != nil {
		return err
	}
	entries, err := os.ReadDir(input)
	if err != nil {
		return err
	}
	sources := map[int][]source{}
	for _, e := range entries {
		if e.IsDir() || !strings.EqualFold(filepath.Ext(e.Name()), ".wav") {
			continue
		}
		f, err := inspect(filepath.Join(input, e.Name()))
		if err != nil {
			fmt.Printf("跳过 %s · %v\n", e.Name(), err)
			continue
		}
		sources[f.frames] = append(sources[f.frames], f)
	}
	if len(sources) == 0 {
		return fmt.Errorf("所选目录没有原版 96 kHz 24 位单声道 WAV。请直接选择录音所在的文件夹")
	}
	stage, err := os.MkdirTemp(filepath.Dir(out), ".kiritan-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(stage)
	var r recipe
	for _, f := range z.File {
		if !filepath.IsLocal(f.Name) {
			return fmt.Errorf("无效资源名")
		}
		fp, err := f.Open()
		if err != nil {
			return err
		}
		raw, err := io.ReadAll(fp)
		fp.Close()
		if err != nil {
			return err
		}
		if f.Name == "recipe.json" {
			if err = json.Unmarshal(raw, &r); err != nil {
				return err
			}
			continue
		}
		name := filepath.Base(f.Name)
		mode := os.FileMode(0644)
		if name == "Settings.command" || name == "KiritanSettings-macOS" {
			if runtime.GOOS != "darwin" {
				continue
			}
			mode = 0755
		}
		if name == "KiritanSettings.exe" && runtime.GOOS != "windows" {
			continue
		}
		dest := filepath.Join(stage, filepath.FromSlash(f.Name))
		if err = os.MkdirAll(filepath.Dir(dest), 0755); err != nil {
			return err
		}
		if err = os.WriteFile(dest, raw, mode); err != nil {
			return err
		}
	}
	if len(r.Clips) != 244 || len(r.Expected) != 530 {
		return fmt.Errorf("不完整的索引")
	}
	dir := filepath.Join(stage, "Singers", "Kiritan-CVVC")
	h := phases(r.FIR)
	for _, c := range r.Clips {
		if strings.HasSuffix(c.Name, "-01") {
			fmt.Printf("[%s/50] 核验并切片\n", c.Name[:2])
		}
		raw, err := readClip(sources, c)
		if err != nil {
			return err
		}
		x := resample(raw, &h)
		if err = r.save(dir, c.Name+".wav", x); err != nil {
			return err
		}
		for _, a := range c.Air {
			y := r.clean(x[a.First:min(a.Last, len(x))], a.At-a.First, a.Limit)
			if err = r.save(dir, a.Name, y); err != nil {
				return err
			}
		}
		if len(c.Links) > 0 {
			soften(x, c)
			if err = r.save(dir, "link-"+c.Name+".wav", x); err != nil {
				return err
			}
		}
	}
	for _, j := range r.Joins {
		if err = r.splice(dir, j); err != nil {
			return err
		}
	}
	for name := range r.Expected {
		if _, err = os.Stat(filepath.Join(dir, name)); err != nil {
			return err
		}
	}
	if err = os.Rename(stage, out); err != nil {
		return err
	}
	fmt.Println("530 个 WAV 均与参考声库一致。已生成", out)
	fmt.Println("请按 output 中 README.txt 的说明安装歌手和插件。")
	return nil
}

func main() {
	fmt.Println("Kiritan Studio  ·  离线导入  /  東北きりたん歌唱データベース ©SSS")
	exe, err := os.Executable()
	if err != nil {
		fmt.Println(err)
		os.Exit(1)
	}
	root := filepath.Dir(exe)
	args := os.Args[1:]
	input := ""
	out := filepath.Join(root, "output")
	in := bufio.NewReader(os.Stdin)
	if len(args) > 0 {
		input = args[0]
	} else {
		fmt.Println("请选择包含 50 个原始 WAV 的文件夹。")
		input, err = pick()
		if err != nil {
			fmt.Println("无法打开选择窗口。请粘贴 WAV 文件夹的完整路径，再按回车。")
			line, _ := in.ReadString('\n')
			input = strings.Trim(strings.TrimSpace(line), "\"'")
		}
	}
	if input == "" {
		fmt.Println("已取消，未写入声库。")
		return
	}
	if len(args) > 1 {
		out = args[1]
	}
	err = run(root, input, out)
	if err != nil {
		fmt.Println("导入未完成 ·", err)
	}
	if len(args) == 0 {
		if err == nil {
			reveal(out)
		}
		fmt.Println("按回车退出")
		in.ReadString('\n')
	}
	if err != nil {
		os.Exit(1)
	}
}
