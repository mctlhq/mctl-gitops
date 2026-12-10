//go:build !darwin && !linux

package auth

// These builds support the in-memory smoke, with no persistent Keychain session.
func lockOpenAIState(path string) (func(), error) {
	return lockTokenFile(path)
}
