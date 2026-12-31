using System;
using System.Windows.Forms;

namespace Studio {
    static class Maintenance {
        [STAThread] static int Main(string[] args) {
            bool quiet = Array.IndexOf(args, "--quiet") >= 0;
            try {
                if(!quiet)Application.EnableVisualStyles();
                Product.RequireHost();
                Product.Check((args.Length == 1 || (args.Length == 2 && args[1] == "--quiet"))
                     && (args[0] == "--uninstall" || args[0] == "--restore"), "Choose Restore or Uninstall.");
                bool restore = args[0] == "--restore";
                string selected = Platform.ExistingRoot();
                Product.Check(selected!=null, "نسخهٔ نصب‌شدهٔ معتبر پیدا نشد.");
                var store = new Store(selected);
                using (Platform.InstallGate())
                using (store.Lock()) {
                    Platform.CheckNotRunning();
                    store.Recover();
                    if (!quiet && !InstallDialog.Confirm(null,restore)) return 2;
                    string saved;
                    if (restore) {
                        saved = Platform.Rollback(store);
                    } else {
                        saved = Inventory.Uninstall(store, Platform.Unregister, Platform.Register);
                    }
                    if (!quiet) {
                        var done=restore?DisplayLanguage.Pick("بازیابی انجام شد.","Restore complete."):
                            DisplayLanguage.Pick("برنامه حذف شد.","Studio was uninstalled.");
                        if(!String.IsNullOrEmpty(saved))
                            done+="\r\n"+DisplayLanguage.Pick("فایل‌های حفظ‌شده","Files kept")+"\r\n\u200e"+saved;
                        InstallDialog.Notify(null,done,false);
                    }
                }
                return 0;
            } catch (Exception ex) {
                if (!quiet) InstallDialog.Notify(null,InstallDialog.Problem(ex,DisplayLanguage.English),true);
                return 1;
            }
        }
    }
}
