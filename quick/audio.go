package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"slices"
)

type clip struct {
	Name, Sha           string
	First, Last, Frames int
	Links               []struct {
		Start       int
		Quiet, Gain float64
	}
	Air []struct {
		Name                   string
		First, Last, At, Limit int
	}
}
type join struct {
	Name, Left, Right              string
	Start, Mid, Second, End, Width int
	Ratio, Scale                   float64
}
type recipe struct {
	FIR      []float64
	SOS      [][6]float64
	ZI       [][2]float64
	Clips    []clip
	Joins    []join
	Expected map[string]string
}
type source struct {
	path   string
	offset int64
	frames int
}

func digest(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }

var le = binary.LittleEndian

// Accept linear mono PCM, including WAVE_FORMAT_EXTENSIBLE with a PCM subformat.
func inspect(path string) (source, error) {
	var zero source
	f, err := os.Open(path)
	if err != nil {
		return zero, err
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil {
		return zero, err
	}
	var head [40]byte
	if _, err = f.ReadAt(head[:12], 0); err != nil {
		return zero, err
	}
	if string(head[:4]) != "RIFF" || string(head[8:12]) != "WAVE" {
		return zero, fmt.Errorf("需要 RIFF WAV")
	}
	ok := false
	for at := int64(12); at+8 <= st.Size(); {
		if _, err = f.ReadAt(head[:8], at); err != nil {
			return zero, err
		}
		n := int64(le.Uint32(head[4:]))
		tag := string(head[:4])
		at += 8
		if at+n > st.Size() {
			return zero, fmt.Errorf("WAV 文件不完整")
		}
		switch tag {
		case "fmt ":
			if n < 16 {
				return zero, fmt.Errorf("fmt 块长度错误")
			}
			if _, err = f.ReadAt(head[:min(n, 40)], at); err != nil {
				return zero, err
			}
			code := le.Uint16(head[:])
			pcm := code == 1 || (code == 65534 && n >= 40 && bytes.Equal(head[24:40], []byte{1, 0, 0, 0, 0, 0, 16, 0, 128, 0, 0, 170, 0, 56, 155, 113}))
			ok = pcm && le.Uint16(head[2:]) == 1 && le.Uint32(head[4:]) == 96000 && le.Uint16(head[12:]) == 3 && le.Uint16(head[14:]) == 24
			if !ok {
				return zero, fmt.Errorf("需要 96 kHz、24 位、单声道 PCM")
			}
		case "data":
			if ok && n%3 == 0 {
				return source{path, at, int(n / 3)}, nil
			}
		}
		at += n + n%2
	}
	return zero, fmt.Errorf("无有效数据")
}
func readClip(sources map[int][]source, c clip) ([]byte, error) {
	n := c.Last - c.First
	for _, frames := range []int{c.Frames, n} {
		for _, src := range sources[frames] {
			start := c.First
			if frames == n {
				start = 0
			}
			f, err := os.Open(src.path)
			if err != nil {
				return nil, err
			}
			raw := make([]byte, 3*n)
			_, err = f.ReadAt(raw, src.offset+int64(start)*3)
			f.Close()
			if err != nil {
				return nil, err
			}
			if digest(raw) == c.Sha {
				return raw, nil
			}
		}
	}
	return nil, fmt.Errorf("未找到原录音 %s.wav 的匹配数据（%s）。请检查录音是否齐全、是否经过转码或裁剪", c.Name[:2], c.Name)
}
func quant(x float64) int16 { return int16(math.RoundToEven(min(32767, max(-32768, x)))) }

// 96 → 44.1 kHz. Align the centre of the symmetric FIR with sample zero.
func phases(fir []float64) [147][44]float64 {
	var out [147][44]float64
	for i, h := range fir {
		out[i%147][43-i/147] = h
	}
	return out
}
func resample(raw []byte, h *[147][44]float64) []int16 {
	n := len(raw) / 3
	x := make([]float64, n+88)
	for j := 0; j < n; j++ {
		i := 3 * j
		value := int32(raw[i])<<8 | int32(raw[i+1])<<16 | int32(raw[i+2])<<24
		x[j+43] = float64(value) / 65536
	}
	y := make([]int16, (n*147+319)/320)
	for i := range y {
		t := 320*i + 3200
		row := &h[t%147]
		start := t / 147
		frame := x[start : start+44]
		v := 0.
		for j, a := range frame {
			v += a * row[j]
		}
		y[i] = quant(v)
	}
	return y
}
func fade(x float64) float64 { return .5 + .5*math.Cos(math.Pi*min(1, max(0, x))) }
func soften(v []int16, c clip) {
	for _, z := range c.Links {
		n := int(math.RoundToEven((z.Quiet + 10) * 44.1))
		for j := range n {
			gain := 1 - (1-z.Gain)*fade((float64(j)/44.1-z.Quiet)/10)
			v[z.Start+j] = quant(float64(v[z.Start+j]) * gain)
		}
	}
}
func (r *recipe) lowpass(y []float64) {
	init := y[0]
	for i, b := range r.SOS {
		u, v := r.ZI[i][0]*init, r.ZI[i][1]*init
		for j, x := range y {
			out := b[0]*x + u
			u = b[1]*x - b[4]*out + v
			v = b[2]*x - b[5]*out
			y[j] = out
		}
	}
}
func (r *recipe) clean(x []int16, at, limit int) []int16 {
	const pad = 15
	n := len(x)
	y := make([]float64, n+pad*2)
	for i, v := range x {
		y[i+pad] = float64(v)
	}
	for j := 1; j <= pad; j++ {
		y[pad-j] = 2*y[pad] - y[pad+j]
		y[pad+n-1+j] = 2*y[pad+n-1] - y[pad+n-1-j]
	}
	r.lowpass(y)
	slices.Reverse(y)
	r.lowpass(y)
	slices.Reverse(y)
	out := make([]int16, n)
	for i, v := range x {
		w := fade((float64(i-at) - float64(limit)*.45) / (float64(limit) * .55))
		out[i] = quant(float64(v) - .88*w*y[pad+i])
	}
	return out
}
func (r *recipe) save(dir, name string, x []int16) error {
	raw := make([]byte, 44+2*len(x))
	copy(raw, "RIFF")
	le.PutUint32(raw[4:], uint32(len(raw)-8))
	copy(raw[8:], "WAVEfmt ")
	le.PutUint32(raw[16:], 16)
	le.PutUint16(raw[20:], 1)
	le.PutUint16(raw[22:], 1)
	le.PutUint32(raw[24:], 44100)
	le.PutUint32(raw[28:], 88200)
	le.PutUint16(raw[32:], 2)
	le.PutUint16(raw[34:], 16)
	copy(raw[36:], "data")
	le.PutUint32(raw[40:], uint32(len(raw)-44))
	for i, v := range x {
		le.PutUint16(raw[44+i*2:], uint16(v))
	}
	if digest(raw) != r.Expected[name] {
		return fmt.Errorf("生成文件与参考版不同 · %s", name)
	}
	return os.WriteFile(filepath.Join(dir, name), raw, 0644)
}
func (r *recipe) splice(dir string, j join) error {
	read := func(name string) ([]int16, error) {
		raw, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil {
			return nil, err
		}
		out := make([]int16, (len(raw)-44)/2)
		for i := range out {
			out[i] = int16(le.Uint16(raw[44+i*2:]))
		}
		return out, nil
	}
	a, err := read(j.Left)
	if err != nil {
		return err
	}
	b, err := read(j.Right)
	if err != nil {
		return err
	}
	n := j.Mid - j.Start
	out := make([]int16, n+j.End-j.Second+882)
	for i, v := range a[j.Start:j.Mid] {
		out[i] = int16(float64(v) * j.Scale)
	}
	for i, v := range b[j.Second:j.End] {
		sample := float64(v) * j.Ratio
		if i < j.Width {
			m := .5 - .5*math.Cos(math.Pi*float64(i)/float64(j.Width-1))
			sample = float64(a[j.Mid+i])*(1-m) + sample*m
		}
		out[n+i] = int16(sample * j.Scale)
	}
	return r.save(dir, j.Name, out)
}
