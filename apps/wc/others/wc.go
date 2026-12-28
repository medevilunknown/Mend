package main

import (
	"fmt"
	"io"
	"os"
)

func isSpace(b byte) bool {
	return b == 32 || b >= 9 && b <= 13
}

func main() {
	block := make([]byte, 65536)
	var lines, words, bytes int64
	inWord := false
	for {
		size, err := os.Stdin.Read(block)
		for _, b := range block[:size] {
			if b == 10 {
				lines++
			}
			space := isSpace(b)
			if !space && !inWord {
				words++
			}
			inWord = !space
		}
		bytes += int64(size)
		if err == io.EOF {
			break
		}
		if err != nil {
			fmt.Fprintln(os.Stderr, "wc:", err)
			os.Exit(1)
		}
	}
	fmt.Printf("%d\n%d\n%d\n", lines, words, bytes)
}
