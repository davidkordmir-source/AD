using System;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;

namespace Studio370 {
    internal sealed class Wizard : Form {
        public readonly Button StartButton, ExitButton, PickButton;
        public readonly CheckBox Option;
        public readonly Label Summary, Status;
        public readonly ProgressBar Progress;
        public readonly TextBox FileLocation;
        public readonly bool IsBuilder;
        bool busy;

        static Label LabelAt(string text, int x, int y, int w, int h, float points, bool bold) {
            return new Label { Left=x, Top=y, Width=w, Height=h, Text=text, AutoEllipsis=true,
                ForeColor=Color.FromArgb(25,49,65), TextAlign=ContentAlignment.MiddleRight,
                RightToLeft=RightToLeft.Yes, Font=new Font("Segoe UI", points,
                bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Point) };
        }
        static Button ButtonAt(string text, int x, int y, int w, bool primary) {
            var b = new Button { Left=x,Top=y,Width=w,Height=41, Text=text, FlatStyle=FlatStyle.Flat,
                Font=new Font("Segoe UI",10.5f,FontStyle.Bold), ForeColor=primary ? Color.White : Color.FromArgb(15,77,85),
                BackColor=primary ? Color.FromArgb(0,104,115) : Color.White, Cursor=Cursors.Hand };
            b.FlatAppearance.BorderColor = Color.FromArgb(0,104,115);
            return b;
        }
        public Wizard(bool owner, string folder) {
            IsBuilder=owner;
            Text=Product.Name + (owner ? " | Owner build" : " | Setup");
            ClientSize=new Size(650,464);
            Font=new Font("Segoe UI",10);
            StartPosition=FormStartPosition.CenterScreen;
            FormBorderStyle=FormBorderStyle.FixedDialog;
            MaximizeBox=false;
            AutoScaleDimensions=new SizeF(96,96);
            AutoScaleMode=AutoScaleMode.Dpi;
            BackColor=Color.FromArgb(247,250,251);
            Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            var head=new Panel { Left=0,Top=0,Width=650,Height=96,BackColor=Color.FromArgb(13,42,59) };
            var title=LabelAt("Fast Viewshed Studio Ultra",28,9,585,46,19,true);
            title.ForeColor=Color.White; title.TextAlign=ContentAlignment.MiddleLeft; title.RightToLeft=RightToLeft.No;
            var meta=LabelAt("3.7.0    /    WINDOWS x64    /    " + (owner ? "OFFLINE BUILDER" : "OFFLINE SETUP"),
                             30,53,570,25,10,true);
            meta.ForeColor=Color.FromArgb(116,225,209); meta.TextAlign=ContentAlignment.MiddleLeft;
            meta.RightToLeft=RightToLeft.No;
            head.Controls.AddRange(new Control[]{title,meta});
            var label=LabelAt(owner ? "ساخت نصب‌کننده برای کاربران" : "نصب مستقل برای کاربر فعلی",24,106,600,36,14,true);
            Summary=LabelAt(owner ?
              "راه‌انداز قبلی را برای خواندن لوگو و کلید عمومی انتخاب کنید. می‌توانید فایل کلید عمومی و تصویر PNG را هم جداگانه انتخاب کنید. هیچ کلید خصوصی لازم نیست." :
              "همهٔ وابستگی‌ها همراه برنامه نصب می‌شوند. نسخه‌های قبلی و اطلاعات مجوز شما باقی می‌مانند. حدود ۴ گیگابایت فضای آزاد لازم است.",28,145,594,66,10.5f,false);
            FileLocation=new TextBox { Left=28, Top=224, Width=owner ? 451 : 594, ReadOnly=true, Text=folder,
                BackColor=Color.White, BorderStyle=BorderStyle.FixedSingle, Font=new Font("Segoe UI",10),
                AccessibleName=owner ? "Original launcher or public key" : "Installation path" };
            PickButton=ButtonAt("انتخاب فایل",493,215,129,false);
            PickButton.Visible=owner;
            Option=new CheckBox { Text="تأیید می‌کنم که کلید عمومی متعلق به صادرکنندهٔ فعلی است.", Visible=owner,
                Checked=false, Left=25, Top=267, Width=597,Height=32,RightToLeft=RightToLeft.Yes };
            if(!owner) Controls.Add(LabelAt("دسترسی از Start و فایل اجرایی روی دسکتاپ • ثبت در برنامه‌های نصب‌شده",28,259,594,40,10,true));
            Status=LabelAt(owner ? "خروجی جدید در پوشهٔ Output ذخیره می‌شود." : "برای فعال‌سازی، مجوز معتبر همین برنامه لازم است.",
                            28,305,594,48,10,false);
            Progress=new ProgressBar { Left=28, Width=594, Height=7, Top=361, Minimum=0, Maximum=100 };
            StartButton=ButtonAt(owner ? "ساخت فایل نصب" : "نصب نسخهٔ ۳٫۷٫۰",437,394,185,true);
            ExitButton=ButtonAt("بستن",28,394,110,false);
            ExitButton.Click+=delegate { Close(); };
            FormClosing+=delegate(object sender, FormClosingEventArgs e) { if (busy) e.Cancel=true; };
            Controls.AddRange(new Control[]{head,label,Summary,FileLocation,PickButton,Option,Status,Progress,StartButton,ExitButton});
            AcceptButton=StartButton; CancelButton=ExitButton;
            PickButton.TabIndex=0; Option.TabIndex=1; StartButton.TabIndex=2; ExitButton.TabIndex=3;
        }
        public void Report(int percent,string text) {
            BeginInvoke((Action)delegate { Progress.Value=percent; Status.Text=text; });
        }
        public void Begin(Func<string> action) {
            if (busy) return;
            busy=true;
            StartButton.Enabled=ExitButton.Enabled=PickButton.Enabled=Option.Enabled=false;
            var thread=new Thread(delegate() {
                try {
                    string message=action();
                    BeginInvoke((Action)delegate {
                        busy=false; Progress.Value=100; Status.Text=IsBuilder ? "ساخت انجام شد." : "نصب با موفقیت انجام شد.";
                        ExitButton.Enabled=true; ExitButton.Focus();
                        MessageBox.Show(this,message,Text,MessageBoxButtons.OK,MessageBoxIcon.Information);
                    });
                } catch (Exception e) {
                    BeginInvoke((Action)delegate {
                        busy=false; Status.Text="عملیات کامل نشد. جزئیات خطا را بررسی کنید.";
                        ExitButton.Enabled=PickButton.Enabled=Option.Enabled=StartButton.Enabled=true;
                        MessageBox.Show(this,e.Message,Text,MessageBoxButtons.OK,MessageBoxIcon.Error);
                    });
                }
            });
            thread.SetApartmentState(ApartmentState.STA);
            thread.Start();
        }
    }
}
