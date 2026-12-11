//go:build darwin || linux

package auth

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"syscall"
	"time"
)

// A kernel lock survives a suspended process and is released when it exits.
// An age-based takeover could let a suspended refresher resume after a peer
// has already read the same credential.
func lockOpenAIState(path string) (func(), error) {
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return nil, err
	}
	file, err := os.OpenFile(path+".flock", os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		return nil, err
	}
	deadline := time.Now().Add(tokenLockWait)
	for {
		err = syscall.Flock(int(file.Fd()), syscall.LOCK_EX|syscall.LOCK_NB)
		if err == nil {
			return func() { _ = file.Close() }, nil
		}
		if !errors.Is(err, syscall.EWOULDBLOCK) && !errors.Is(err, syscall.EINTR) {
			_ = file.Close()
			return nil, fmt.Errorf("locking OpenAI session: %w", err)
		}
		if time.Now().After(deadline) {
			_ = file.Close()
			return nil, errTokenLockBusy
		}
		time.Sleep(100 * time.Millisecond)
	}
}
