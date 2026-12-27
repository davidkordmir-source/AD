package main

import (
	"fmt"
	"os"
	"path/filepath"
	"syscall"
	"unsafe"
)

var user32 = syscall.NewLazyDLL("user32.dll")
var msg = user32.NewProc("MessageBoxW")
var kernel = syscall.NewLazyDLL("kernel32.dll")
var openMutex = kernel.NewProc("OpenMutexW")
var closeHandle = kernel.NewProc("CloseHandle")

func utf(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }
func message(s string, kind uintptr) uintptr {
	r, _, _ := msg.Call(0, uintptr(unsafe.Pointer(utf(s))), uintptr(unsafe.Pointer(utf("Fast Viewshed Studio | 3.6.6"))), kind)
	return r
}
func main() {
	root := filepath.Join(os.Getenv("LOCALAPPDATA"), "Programs", "FastViewshed")
	if len(os.Args) > 1 {
		root = os.Args[1]
	}
	if len(os.Args) > 2 || !filepath.IsAbs(root) {
		message("مسیر پوشهٔ برنامه نامعتبر است.", 0x10)
		return
	}
	if _, err := os.Stat(filepath.Join(root, "FastViewshed.exe")); err != nil {
		message("نسخهٔ نصب‌شده پیدا نشد. اگر برنامه در مسیر دیگری است، پوشهٔ دارای FastViewshed.exe را روی این فایل بکشید. این بسته فقط برای ارتقای نسخهٔ ۳٫۶٫۴ یا ۳٫۶٫۵ است.", 0x30)
		return
	}
	if message("برای به‌روزرسانی، Fast Viewshed را ببندید. فقط فایل‌های رابط در پوشهٔ زیر جایگزین می‌شوند و نسخهٔ قبلی پشتیبان‌گیری می‌شود:\n\n"+root+"\n\nادامه می‌دهید؟", 0x124) != 6 {
		return
	}
	running, _, _ := openMutex.Call(0x00100000, 0, uintptr(unsafe.Pointer(utf("FastViewshed.Desktop.Running"))))
	if running != 0 {
		closeHandle.Call(running)
		message("برنامه هنوز باز است. آن را ببندید و دوباره اجرا کنید.", 0x30)
		return
	}
	backup, err := install(root)
	if err != nil {
		message(fmt.Sprintf("ارتقا کامل نشد.\n\n%v\n\nمسیر پشتیبان: %s", err, backup), 0x10)
		return
	}
	if backup == "" {
		message("نسخهٔ Studio ۳٫۶٫۶ از قبل نصب شده است.", 0x40)
		return
	}
	message("نسخهٔ Studio ۳٫۶٫۶ نصب شد. حالا برنامه را عادی باز کنید.\n\nپوشهٔ نسخهٔ پشتیبان:\n"+backup, 0x40)
}
