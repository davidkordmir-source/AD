using System;
using System.IO;
using System.Windows.Forms;

namespace Studio371 {
    static class Maintenance {
        [STAThread] static int Main(string[] args) {
            bool quiet = Array.IndexOf(args, "--quiet") >= 0;
            try {
                Product.RequireHost();
                Product.Check((args.Length == 1 || (args.Length == 2 && args[1] == "--quiet"))
                     && (args[0] == "--uninstall" || args[0] == "--restore"), "Choose Restore or Uninstall.");
                bool restore = args[0] == "--restore";
                string selected = Platform.ExistingRoot();
                Product.Check(selected!=null, "نسخهٔ نصب‌شدهٔ معتبر پیدا نشد.");
                var store = new Store(selected);
                using (store.Lock()) {
                    Platform.CheckNotRunning();
                    store.Recover();
                    var message = restore ? "نسخهٔ پشتیبان قبلی بازیابی شود؟ از نصب فعلی هم پشتیبان گرفته می‌شود."
                        : "این نسخه برای کاربر جاری حذف شود؟ مجوز، پرونده‌های کاربر و نسخه‌های قبلی حفظ می‌شوند.";
                    if (!quiet && MessageBox.Show(message, Product.Name, MessageBoxButtons.YesNo,
                          MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return 2;
                    string saved;
                    if (restore) {
                        var backup = store.Latest();
                        Inventory.VerifyProgram(backup);
                        saved = store.Apply(backup, Platform.Initialize, Platform.Register);
                    } else {
                        saved = Inventory.Uninstall(store, Platform.Unregister, Platform.Register);
                    }
                    if (!quiet) MessageBox.Show((restore ? "بازیابی انجام شد." : "برنامه حذف شد.") +
                        (saved == null ? "" : "\r\nفایل‌های حفظ‌شده\r\n" + saved), Product.Name);
                }
                return 0;
            } catch (Exception ex) {
                if (!quiet) MessageBox.Show(ex.Message, Product.Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
