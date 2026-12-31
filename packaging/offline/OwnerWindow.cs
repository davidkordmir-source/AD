// Single branded entry point for preparing an independent customer setup.
using System;
using System.IO;
using System.Diagnostics;
using System.Reflection;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace Studio {
    internal sealed class OwnerWindow : Form {
        [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        internal static void EnableDpi() {
            try { if(!SetProcessDpiAwarenessContext(new IntPtr(-4)))SetProcessDPIAware(); }
            catch(EntryPointNotFoundException) {SetProcessDPIAware();}
        }
        internal static readonly Color Ink=Color.FromArgb(10,36,56), Sea=Color.FromArgb(0,108,103),
            Muted=Color.FromArgb(66,89,107), Mist=Color.FromArgb(242,247,249), Error=Color.FromArgb(157,51,33);
        const int W=966,H=616;
        float scale=1;
        byte[] verifier, logo, original;
        IssuerVault signer;
        string last;
        bool busy;
        readonly PictureBox display=new PictureBox();
        readonly Label first=new Label(),second=new Label(),name=new Label(),title=new Label(),sub=new Label(),
            info=new Label(),keyStatus=new Label(),imageStatus=new Label(),state=new Label(),about=new Label();
        readonly Button choose=new Button(),pick=new Button(),use=new Button(),view=new Button(),
            start=new Button(),open=new Button(),help=new Button();
        readonly ProgressBar progress=new ProgressBar();
        readonly ToolTip hints=new ToolTip();
        readonly Bitmap background, brand;
        internal static RectangleF BoundsFor(Size image, Size canvas) {
            float ratio=Math.Min(364f/image.Width,206f/image.Height);
            float w=image.Width*ratio,h=image.Height*ratio,x=canvas.Width/820f,y=canvas.Height/456f;
            return new RectangleF((226-w/2)*x,(132-h/2)*y,w*x,h*y);
        }
        internal Bitmap Render(int w,int h) {
            var result=new Bitmap(w,h);
            using(var g=Graphics.FromImage(result)) {
                g.InterpolationMode=InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode=PixelOffsetMode.HighQuality;
                g.DrawImage(background,new Rectangle(0,0,w,h),0,0,820,456,GraphicsUnit.Pixel);
                if(logo!=null)using(var stream=new MemoryStream(logo,false))
                    using(var image=Image.FromStream(stream)) {
                        using(var attributes=new System.Drawing.Imaging.ImageAttributes()){
                            attributes.SetWrapMode(WrapMode.TileFlipXY);
                            g.DrawImage(image,Rectangle.Round(BoundsFor(image.Size,result.Size)),0,0,
                                    image.Width,image.Height,GraphicsUnit.Pixel,attributes);
                        }
                    }
            }
            return result;
        }
        static Bitmap Picture(string asset) {
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(asset))
            using(var source=Image.FromStream(stream))return new Bitmap(source);
        }
        internal OwnerWindow() {
            AutoScaleMode=AutoScaleMode.None;FormBorderStyle=FormBorderStyle.FixedSingle;
            MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
            Text=Product.Name+"   •   کیت آفلاین مالک";AccessibleName=Text;
            Icon=Icon.ExtractAssociatedIcon(typeof(OwnerWindow).Assembly.Location);
            BackColor=Mist;DoubleBuffered=true;KeyPreview=true;
            background=Picture("Opening");brand=Picture("ProductMark");
            Add(name,"Fast Viewshed",Color.White,false);
            Add(sub,"STUDIO ULTRA     /     "+Product.Version,Color.FromArgb(129,230,214),false);
            Add(title,"کیت آفلاین مالک",Color.White,true);
            Add(info,"ساخت نصب‌کننده   •   صدور لایسنس",Color.FromArgb(174,216,226),true);
            Add(about,"پیش‌نمایش صفحهٔ آغاز",Ink,true);
            Add(first,"۱   صادرکنندهٔ لایسنس",Ink,true);
            Add(second,"۲   لوگوی صفحهٔ آغاز",Ink,true);
            Add(keyStatus,"برای صدور یا ایجاد هویت، دکمهٔ زیر را بزنید.",Muted,true);
            Add(imageStatus,"لوگو فقط هنگام بارگذاری نمایش داده می‌شود.",Muted,true);
            Add(state,"برای شروع «مدیریت هویت و صدور لایسنس» را باز کنید.",Muted,true);
            display.SizeMode=PictureBoxSizeMode.Zoom;display.AccessibleName=about.Text;
            display.BackColor=Ink;display.TabStop=false;Controls.Add(display);
            Button(choose,"فقط ساخت با فایل عمومی یا EXE قبلی",6,false);
            Button(pick,"انتخاب PNG",1,false);
            Button(use,"تصویر راه‌انداز",2,false);use.Enabled=false;
            Button(view,"نمایش در اندازهٔ کامل",3,false);
            Button(start,"ساخت خروجی",4,true);start.Enabled=false;
            Button(open,"پوشهٔ خروجی",5,false);open.Enabled=Directory.Exists(Offline.Out);
            Button(help,"مدیریت هویت و صدور لایسنس",0,true);
            hints.SetToolTip(choose,"public_key.json  /  FastViewshed.exe");
            hints.SetToolTip(use,"استفاده از لوگوی موجود در راه‌انداز اصلی انتخاب‌شده");
            hints.SetToolTip(pick,"فقط PNG • حاشیهٔ کاملاً شفاف خودکار حذف می‌شود");
            progress.AccessibleName="درصد پیشرفت ساخت";progress.TabStop=false;
            progress.RightToLeft=RightToLeft.Yes;progress.RightToLeftLayout=true;
            Controls.Add(progress);
            choose.Click+=delegate{Pick(true);};pick.Click+=delegate{Pick(false);};
            use.Click+=delegate{if(original!=null)ShowImage(original);};
            start.Click+=delegate{Build();};view.Click+=delegate{Preview();};display.DoubleClick+=delegate{Preview();};
            open.Click+=delegate{OpenFolder();};
            help.Click+=delegate{OpenIssuer();};
            FormClosing+=delegate(object sender,FormClosingEventArgs e){if(busy)e.Cancel=true;};
            AcceptButton=start;
            using(var g=CreateGraphics())Fit(g.DpiX,Screen.FromControl(this).WorkingArea);
        }
        void Add(Label label,string caption,Color color,bool rtl) {
            label.Text=caption;label.UseMnemonic=false;label.BackColor=Color.Transparent;
            label.TextAlign=ContentAlignment.MiddleLeft;label.ForeColor=color;label.AutoEllipsis=true;
            label.RightToLeft=rtl?RightToLeft.Yes:RightToLeft.No;
            Controls.Add(label);
        }
        void Button(Button button,string caption,int tab,bool primary) {
            button.Text=button.AccessibleName=caption;button.TabIndex=tab;
            button.FlatStyle=FlatStyle.Flat;button.UseVisualStyleBackColor=false;
            button.Cursor=Cursors.Hand;button.BackColor=primary?Sea:Color.White;
            button.ForeColor=primary?Color.White:Sea;
            button.FlatAppearance.BorderColor=primary?Sea:Color.FromArgb(190,214,222);
            button.FlatAppearance.MouseOverBackColor=primary?Color.FromArgb(3,83,88):Color.FromArgb(222,246,242);
            button.RightToLeft=RightToLeft.Yes;Controls.Add(button);
        }
        int U(float n){return (int)Math.Round(n*scale);}
        void Position(Control c,int x,int y,int w,int h,float size,bool bold) {
            c.Bounds=new Rectangle(U(x),U(y),U(w),U(h));
            if(size>0)c.Font=new Font("Segoe UI",Math.Max(9,size*scale),bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
        }
        internal void Fit(float dpi,Rectangle available) {
            scale=Math.Max(.65f,Math.Min(dpi/96f,Math.Min((available.Width-24f)/W,(available.Height-62f)/H)));
            SuspendLayout();
            ClientSize=new Size(U(W),U(H));
            Position(name,101,14,350,36,24,true);Position(sub,102,49,350,23,13,true);
            Position(title,535,11,389,39,23,true);Position(info,540,48,384,27,14,false);
            Position(about,48,117,439,37,18,true);Position(display,47,166,441,245,0,false);
            Position(view,47,428,441,42,15,true);
            Position(first,566,117,352,37,18,true);Position(keyStatus,566,151,352,53,15,false);
            Position(help,566,208,352,44,15,true);
            Position(second,566,272,352,35,18,true);Position(imageStatus,566,307,352,57,15,false);
            Position(pick,749,368,169,42,15,true);Position(use,566,368,171,42,15,true);
            Position(choose,566,428,352,42,14,true);
            Position(progress,27,505,912,6,0,false);
            Position(start,742,538,197,50,17,true);Position(open,25,538,167,50,15,true);
            Position(state,210,526,508,75,15,false);
            ResumeLayout(false);UpdatePreview();Invalidate(true);
        }
        protected override void WndProc(ref Message m) {
            if(m.Msg==0x02E0 && background!=null && IsHandleCreated) {
                var target=(RectangleNative)Marshal.PtrToStructure(m.LParam,typeof(RectangleNative));
                var area=Screen.FromPoint(new Point(target.Left,target.Top)).WorkingArea;
                Fit((int)(m.WParam.ToInt64()&0xffff),area);
                Location=new Point(Math.Max(area.Left,Math.Min(area.Right-Width,target.Left)),Math.Max(area.Top,Math.Min(area.Bottom-Height,target.Top)));
                m.Result=IntPtr.Zero;return;
            }
            base.WndProc(ref m);
        }
        [StructLayout(LayoutKind.Sequential)]
        struct RectangleNative { public int Left,Top,Right,Bottom; }
        protected override void OnPaint(PaintEventArgs e) {
            base.OnPaint(e);
            var g=e.Graphics;
            using(var b=new LinearGradientBrush(new Rectangle(0,0,ClientSize.Width,U(91)),Ink,Color.FromArgb(10,77,83),0f))
                g.FillRectangle(b,0,0,ClientSize.Width,U(90));
            g.FillRectangle(Brushes.White,U(25),U(106),U(485),U(383));
            g.FillRectangle(Brushes.White,U(544),U(106),U(395),U(383));
            g.FillRectangle(Brushes.White,0,U(510),ClientSize.Width,U(106));
            using(var line=new Pen(Color.FromArgb(215,231,235)))
                g.DrawLine(line,U(566),U(264),U(918),U(264));
            if(brand!=null)g.DrawImage(brand,new Rectangle(U(28),U(18),U(54),U(54)));
        }
        void SetState(string text,bool failed) {
            state.ForeColor=failed?Error:Sea;state.Text=state.AccessibleName=text;hints.SetToolTip(state,text);
        }
        void UpdatePreview() {
            if(background==null||display.Width<1)return;
            var prior=display.Image;
            display.Image=Render(display.Width,display.Height);
            if(prior!=null)prior.Dispose();
        }
        void Ready() {
            start.Enabled=!busy && logo!=null && verifier!=null;
            SetState(verifier==null?"فایل عمومی معتبر صادرکننده را انتخاب کنید.":
                (logo==null?"یک تصویر PNG برای شروع برنامه انتخاب کنید.":"آمادهٔ ساخت  •  فقط نصب‌کننده و هش آن را به مشتری بدهید."),false);
        }
        void ShowImage(byte[] bytes) {
            using(var stream=new MemoryStream(bytes,false))using(var picture=Image.FromStream(stream)) {
                imageStatus.Text=picture.Width+" × "+picture.Height+" پیکسل مؤثر   •   آیکون برنامه ثابت است";
            }
            logo=bytes;UpdatePreview();Ready();
        }
        internal void SelectPublic(string file) {
            byte[] selected=Offline.PublicInput(file);
            byte[] previous=null;
            if(String.Equals(Path.GetFileName(file),"FastViewshed.exe",StringComparison.OrdinalIgnoreCase))
                try {previous=Offline.Startup(file);} catch(InvalidDataException) {}
            ApplyPublic(selected,previous);
        }
        void ApplyPublic(byte[] selected,byte[] previous) {
            signer=null;
            // Clear the old artwork whenever the issuer changes.
            if(verifier!=null && Product.Hash(selected)!=Product.Hash(verifier)) {
                logo=null;imageStatus.Text="تصویر متناسب با صادرکننده را انتخاب کنید.";UpdatePreview();
            }
            verifier=selected;original=previous;
            use.Enabled=original!=null;
            keyStatus.Text="ورودی عمومی خوانده شد. از اصالت منبع آن مطمئن شوید.";
            if(original!=null && logo==null) ShowImage(original);
            Ready();
        }
        internal void SelectImage(string file) { ShowImage(Offline.Startup(file)); }
        void Pick(bool identity) {
            using(var dialog=new OpenFileDialog()) {
                dialog.Title=identity?"تأییدکنندهٔ مجوز از منبع مورد اعتماد":"تصویر شروع برنامه";
                dialog.Filter=identity?"Fast Viewshed|public_key.json;FastViewshed.exe":"PNG|*.png";
                dialog.RestoreDirectory=true;dialog.Multiselect=false;dialog.CheckFileExists=true;
                if(dialog.ShowDialog(this)!=DialogResult.OK)return;
                try {
                    if(identity)SelectPublic(dialog.FileName);else SelectImage(dialog.FileName);
                } catch(Exception ex) {
                    if(identity) {
                        signer=null;verifier=null;original=null;logo=null;use.Enabled=false;UpdatePreview();
                        keyStatus.Text="فایل معتبر دیگری انتخاب کنید.";
                        imageStatus.Text="تصویر شروع را برای همین صادرکننده از نو انتخاب کنید.";
                    }
                    else { logo=null;UpdatePreview();imageStatus.Text="تصویر خوانده نشد."; }
                    start.Enabled=false;
                    SetState(Offline.SafeError(ex),true);
                }
            }
        }
        void Preview() {
            using(var window=new Form()) {
                var area=Screen.FromControl(this).WorkingArea;
                float ratio=Math.Min(scale,Math.Min((area.Width-32)/820f,(area.Height-84)/456f));
                window.StartPosition=FormStartPosition.CenterParent;window.AutoScaleMode=AutoScaleMode.None;
                window.ClientSize=new Size((int)(820*ratio),(int)(456*ratio));
                window.Text="پیش‌نمایش  •  "+Product.Name;window.Icon=Icon;window.KeyPreview=true;
                window.MaximizeBox=false;window.FormBorderStyle=FormBorderStyle.FixedDialog;
                window.KeyDown+=delegate(object o,KeyEventArgs a){ if(a.KeyCode==Keys.Escape)window.Close(); };
                using(var image=Render(window.ClientSize.Width,window.ClientSize.Height)) {
                    window.BackgroundImage=image;window.BackgroundImageLayout=ImageLayout.Zoom;
                    window.Click+=delegate{window.Close();};window.ShowDialog(this);
                }
            }
        }
        void OpenFolder() {
            string dir=last??Offline.Out;
            try {
                Product.LocalOnly(dir);
                if(!Directory.Exists(dir))throw new DirectoryNotFoundException();
                Process.Start(new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"explorer.exe"),Product.Quote(dir)) {UseShellExecute=false});
            } catch(Exception) { SetState("پوشهٔ خروجی پیدا نشد. مسیر Output کنار ابزار ساخت را بررسی کنید.",true); }
        }
        internal void OpenIssuer() {
            if(busy)return;
            using(var window=new IssuerView(this,signer))window.ShowDialog(this);
        }
        internal void AttachOwner(IssuerVault owner) {
            byte[] publicOnly=Offline.PublicInput(owner.PublicFile);
            IssuerError.Need(IssuerVault.Identity(publicOnly)==owner.KeyId,"هویت انتخاب‌شده تغییر کرده است.");
            ApplyPublic(publicOnly,null);
            signer=owner;
            keyStatus.Text="هویت تأیید شد   •   "+owner.KeyId.Substring(0,16);
        }
        void SetBusy(bool value) {
            busy=value;
            choose.Enabled=pick.Enabled=help.Enabled=!value;
            use.Enabled=!value && original!=null;
            open.Enabled=!value && Directory.Exists(Offline.Out);
            start.Enabled=!value && logo!=null && verifier!=null;
        }
        void Progress(int number,string label) {
            if(InvokeRequired){BeginInvoke((Action<int,string>)Progress,number,label);return;}
            progress.Value=number;SetState(label,false);
        }
        void Build() {
            if(busy || verifier==null || logo==null)return;
            SetBusy(true);progress.Value=0;
            var thread=new Thread(new ThreadStart(delegate {
                try {
                    var output=Offline.Build(verifier,logo,Progress);
                    BeginInvoke(new Action(delegate{
                        last=output;SetBusy(false);SetState("آماده شد. «پوشهٔ خروجی» را باز کنید و فقط دو فایل آن را بفرستید.",false);
                        open.Focus();
                    }));
                } catch(Exception ex) {
                    var message=Offline.SafeError(ex);
                    BeginInvoke(new Action(delegate{SetBusy(false);progress.Value=0;SetState(message,true);}));
                }
            }));
            thread.Start();
        }
        protected override void Dispose(bool disposing) {
            if(disposing){if(display.Image!=null)display.Image.Dispose();hints.Dispose();
                if(background!=null)background.Dispose();if(brand!=null)brand.Dispose();}
            base.Dispose(disposing);
        }
    }
}
