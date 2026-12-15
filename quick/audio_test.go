package main

import (
	"os"
	"path/filepath"
	"slices"
	"testing"
)

func TestPCMAndAlignment(t *testing.T) {
	fir := make([]float64, 6401)
	fir[3200] = 1
	phases := phases(fir)
	raw := make([]byte, 321*3)
	copy(raw, []byte{0, 0, 128})
	copy(raw[320*3:], []byte{255, 255, 127})
	x := resample(raw, &phases)
	if len(x) != 148 || x[0] != -32768 || x[147] != 32767 {
		t.Fatal("bad signed PCM or phase")
	}
	if !slices.Equal(x[1:147], make([]int16, 146)) {
		t.Fatal("misaligned impulse")
	}
}
func TestRead(t *testing.T) {
	dir := t.TempDir()
	file := filepath.Join(dir, "声源 1.wav")
	buf := make([]byte, 44+18)
	copy(buf, "RIFF")
	le.PutUint32(buf[4:], 54)
	copy(buf[8:], "WAVEfmt ")
	le.PutUint32(buf[16:], 16)
	le.PutUint16(buf[20:], 1)
	le.PutUint16(buf[22:], 1)
	le.PutUint32(buf[24:], 96000)
	le.PutUint32(buf[28:], 288000)
	le.PutUint16(buf[32:], 3)
	le.PutUint16(buf[34:], 24)
	copy(buf[36:], "data")
	le.PutUint32(buf[40:], 18)
	for i := 44; i < len(buf); i++ {
		buf[i] = byte(i)
	}
	if err := os.WriteFile(file, buf, 0644); err != nil {
		t.Fatal(err)
	}
	s, err := inspect(file)
	if err != nil {
		t.Fatal(err)
	}
	if s.frames != 6 {
		t.Fatal(s)
	}
	c := clip{Name: "01-01", First: 1, Last: 4, Frames: 6, Sha: digest(buf[47:56])}
	sources := map[int][]source{6: {s}}
	if _, err = readClip(sources, c); err != nil {
		t.Fatal(err)
	}
	c.Sha = "bad"
	if _, err = readClip(sources, c); err == nil {
		t.Fatal("accepted wrong input")
	}
	le.PutUint32(buf[24:], 44100)
	if err = os.WriteFile(file, buf, 0644); err != nil {
		t.Fatal(err)
	}
	if _, err = inspect(file); err == nil {
		t.Fatal("accepted wrong rate")
	}
}
func TestKeepExisting(t *testing.T) {
	d := t.TempDir()
	f := filepath.Join(d, "output")
	if err := os.WriteFile(f, []byte("keep"), 0644); err != nil {
		t.Fatal(err)
	}
	if run(d, d, f) == nil {
		t.Fatal("overwriting output")
	}
	if data, _ := os.ReadFile(f); string(data) != "keep" {
		t.Fatal("lost old file")
	}
}
