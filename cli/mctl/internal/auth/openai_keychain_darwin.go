//go:build darwin && cgo

package auth

/*
#cgo LDFLAGS: -framework Security -framework CoreFoundation
#cgo CFLAGS: -Wno-deprecated-declarations
#include <Security/Security.h>
#include <stdlib.h>

// The login keychain's generic password API keeps the credential in this
// process. In particular it never passes JSON to a child process in argv.
static const char service[] = "ai.mctl.openai.siwc";
static const char account[] = "personal";

static OSStatus lookup(UInt32 *length, void **data, SecKeychainItemRef *item) {
 return SecKeychainFindGenericPassword(NULL, sizeof(service)-1, service,
   sizeof(account)-1, account, length, data, item);
}

static OSStatus save(UInt32 length, const void *data) {
 SecKeychainItemRef item = NULL;
 OSStatus status = lookup(NULL, NULL, &item);
 if (status == errSecItemNotFound) {
  return SecKeychainAddGenericPassword(NULL, sizeof(service)-1, service,
    sizeof(account)-1, account, length, data, NULL);
 }
 if (status != errSecSuccess) return status;
 status = SecKeychainItemModifyAttributesAndData(item, NULL, length, data);
 CFRelease(item);
 return status;
}
*/
import "C"

import (
	"fmt"
	"unsafe"
)

func readOpenAIKeychain() ([]byte, error) {
	var size C.UInt32
	var data unsafe.Pointer
	status := C.lookup(&size, &data, nil)
	if status == C.errSecItemNotFound {
		return nil, nil
	}
	if status != C.errSecSuccess {
		return nil, fmt.Errorf("read OpenAI Keychain item: OSStatus %d", status)
	}
	defer C.SecKeychainItemFreeContent(nil, data)
	return C.GoBytes(data, C.int(size)), nil
}

func writeOpenAIKeychain(data []byte) error {
	status := C.save(C.UInt32(len(data)), unsafe.Pointer(&data[0]))
	if status != C.errSecSuccess {
		return fmt.Errorf("save OpenAI Keychain item: OSStatus %d", status)
	}
	return nil
}
