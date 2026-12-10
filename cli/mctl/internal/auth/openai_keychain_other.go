//go:build !darwin || !cgo

package auth

import "errors"

var errOpenAIKeychain = errors.New("persistent OpenAI sign-in requires a macOS build with cgo and Keychain")

func readOpenAIKeychain() ([]byte, error) { return nil, errOpenAIKeychain }
func writeOpenAIKeychain([]byte) error    { return errOpenAIKeychain }
