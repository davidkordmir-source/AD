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
    // Keep inactive actions legible on a charcoal surface. Leave focus,
    // accessibility, keyboard activation and high contrast to Windows.
    internal sealed class OwnerAction : Button {
        protected override void OnPaint(PaintEventArgs e) {
            if(Enabled || SystemInformation.HighContrast){base.OnPaint(e);return;}
            e.Graphics.Clear(OwnerWindow.Mist);
            ControlPaint.DrawBorder(e.Graphics,ClientRectangle,OwnerWindow.Edge,ButtonBorderStyle.Solid);
            var flags=TextFormatFlags.NoPrefix|TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|
                TextFormatFlags.SingleLine|TextFormatFlags.EndEllipsis;
            if(RightToLeft==RightToLeft.Yes)flags|=TextFormatFlags.RightToLeft;
            TextRenderer.DrawText(e.Graphics,Text,Font,ClientRectangle,OwnerWindow.Muted,flags);
        }
    }
    internal sealed class OwnerOption : CheckBox {
        protected override void OnPaint(PaintEventArgs e) {
            if(Enabled || SystemInformation.HighContrast){base.OnPaint(e);return;}
            bool rtl=RightToLeft==RightToLeft.Yes;
            var size=Math.Max(11,Font.Height*2/3);
            var box=new Rectangle(rtl?Width-size:0,(Height-size)/2,size,size);
            e.Graphics.Clear(BackColor);
            ControlPaint.DrawCheckBox(e.Graphics,box,ButtonState.Inactive|(Checked?ButtonState.Checked:ButtonState.Normal));
            var caption = new Rectangle(rtl?0:size+8,0,Width-size-8,Height);
            TextRenderer.DrawText(e.Graphics,Text,Font,caption,OwnerWindow.Muted,
                TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.NoPrefix|
                (rtl?TextFormatFlags.RightToLeft|TextFormatFlags.Right:TextFormatFlags.Left));
        }
    }
    internal sealed class OwnerWindow : Form {
        [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        internal static void EnableDpi() {
            try { if(!SetProcessDpiAwarenessContext(new IntPtr(-4)))SetProcessDPIAware(); }
            catch(EntryPointNotFoundException) {SetProcessDPIAware();}
        }
        internal static readonly Color Ink=Color.FromArgb(243,246,250), Sea=Color.FromArgb(8,121,110),
            Muted=Color.FromArgb(183,198,214), Mist=Color.FromArgb(23,28,35), Error=Color.FromArgb(255,170,152),
            Card=Color.FromArgb(34,42,52), Accent=Color.FromArgb(100,224,195), Edge=Color.FromArgb(74,95,111);
        static RightToLeft Direction { get { return DisplayLanguage.English?RightToLeft.No:RightToLeft.Yes; } }
        readonly Button language=new OwnerAction();
        const int W=966,H=616;
        float scale=1;
        byte[] verifier, logo, original;
        IssuerVault signer;
        string last;
        bool busy;
        readonly PictureBox display=new PictureBox();
        readonly Label first=new Label(),second=new Label(),name=new Label(),title=new Label(),sub=new Label(),
            info=new Label(),keyStatus=new Label(),imageStatus=new Label(),state=new Label(),about=new Label();
        readonly Button choose=new OwnerAction(),pick=new OwnerAction(),use=new OwnerAction(),view=new OwnerAction(),
            start=new OwnerAction(),open=new OwnerAction(),help=new OwnerAction();
        readonly ProgressBar progress=new ProgressBar();
        readonly ToolTip hints=new ToolTip();
        Bitmap background;
        readonly Bitmap brand;
        internal static RectangleF BoundsFor(Size image, Size canvas) {
            float ratio=Math.Min(364f/image.Width,206f/image.Height);
            float w=image.Width*ratio,h=image.Height*ratio,x=canvas.Width/820f,y=canvas.Height/456f;
            return new RectangleF((410-w/2)*x,(149-h/2)*y,w*x,h*y);
        }
        internal Bitmap Render(int w,int h) {
            var result=new Bitmap(w,h);
            using(var g=Graphics.FromImage(result)) {
                g.InterpolationMode=InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode=PixelOffsetMode.HighQuality;
                g.DrawImage(background,new Rectangle(0,0,w,h),0,0,820,456,GraphicsUnit.Pixel);
                if(logo==null) g.DrawImage(brand,Rectangle.Round(BoundsFor(brand.Size,result.Size)));
                else using(var stream=new MemoryStream(logo,false))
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
            Icon=Icon.ExtractAssociatedIcon(typeof(OwnerWindow).Assembly.Location);
            BackColor=Mist;DoubleBuffered=true;KeyPreview=true;
            background=Picture(DisplayLanguage.English?"English":"Opening");brand=Picture("ProductMark");
            Add(name,"Fast Viewshed",Color.White,false);
            Add(sub,"STUDIO ULTRA     /     "+Product.Version,Color.FromArgb(129,230,214),false);
            Add(title,"",Color.White,true);
            Add(info,"",Color.FromArgb(174,216,226),true);
            Add(about,"",Ink,true);
            Add(first,"",Ink,true);
            Add(second,"",Ink,true);
            Add(keyStatus,"",Muted,true);
            Add(imageStatus,"",Muted,true);
            Add(state,"",Muted,true);
            display.SizeMode=PictureBoxSizeMode.Zoom;display.AccessibleName=about.Text;
            display.BackColor=Card;display.TabStop=false;Controls.Add(display);
            Button(choose,"",6,false);
            Button(pick,"",1,false);
            Button(use,"",2,false);use.Enabled=false;
            Button(view,"",3,false);
            Button(start,"",4,true);start.Enabled=false;
            Button(open,"",5,false);open.Enabled=Directory.Exists(Offline.Out);
            Button(help,"",0,true);
            hints.SetToolTip(choose,"public_key.json  /  FastViewshed.exe");
            progress.RightToLeft=Direction;progress.RightToLeftLayout=!DisplayLanguage.English;
            Button(language,"",7,false);
            language.AccessibleDescription="زبان / Language";
            language.Click+=delegate{SwitchLanguage();};
            Controls.Add(progress);
            choose.Click+=delegate{Pick(true);};pick.Click+=delegate{Pick(false);};
            use.Click+=delegate{if(original!=null)ShowImage(original);};
            start.Click+=delegate{Build();};view.Click+=delegate{Preview();};display.DoubleClick+=delegate{Preview();};
            open.Click+=delegate{OpenFolder();};
            help.Click+=delegate{OpenIssuer();};
            FormClosing+=delegate(object sender,FormClosingEventArgs e){if(busy)e.Cancel=true;};
            ApplyLanguage();
            AcceptButton=start;
            using(var g=CreateGraphics())Fit(g.DpiX,Screen.FromControl(this).WorkingArea);
        }
        void ApplyLanguage() {
            title.Text=title.AccessibleName=DisplayLanguage.Pick("کیت آفلاین مالک","Offline owner kit");
            info.Text=info.AccessibleName=DisplayLanguage.Pick("ساخت نصب‌کننده   •   صدور لایسنس","Build installers   •   Issue licenses");
            about.Text=about.AccessibleName=DisplayLanguage.Pick("پیش‌نمایش صفحهٔ آغاز","Startup preview");
            first.Text=first.AccessibleName=DisplayLanguage.Pick("۱   صادرکنندهٔ لایسنس","1   License issuer");
            second.Text=second.AccessibleName=DisplayLanguage.Pick("۲   لوگوی صفحهٔ آغاز","2   Startup logo");
            keyStatus.Text=keyStatus.AccessibleName=DisplayLanguage.Pick("برای صدور یا ایجاد هویت، دکمهٔ زیر را بزنید.","Open the issuer below to manage your identity.");
            imageStatus.Text=imageStatus.AccessibleName=DisplayLanguage.Pick("لوگو فقط هنگام بارگذاری نمایش داده می‌شود.","Your logo only appears while the app loads.");
            state.Text=state.AccessibleName=DisplayLanguage.Pick("برای شروع «مدیریت هویت و صدور لایسنس» را باز کنید.","Start with “Identity and license issuer”.");
            choose.Text=choose.AccessibleName=DisplayLanguage.Pick("فقط ساخت با فایل عمومی یا EXE قبلی","Build only with public key or EXE");
            pick.Text=pick.AccessibleName=DisplayLanguage.Pick("انتخاب PNG","Choose PNG");
            use.Text=use.AccessibleName=DisplayLanguage.Pick("تصویر راه‌انداز","Reuse EXE logo");
            view.Text=view.AccessibleName=DisplayLanguage.Pick("نمایش در اندازهٔ کامل","Full-size preview");
            start.Text=start.AccessibleName=DisplayLanguage.Pick("ساخت خروجی","Build installer");
            open.Text=open.AccessibleName=DisplayLanguage.Pick("پوشهٔ خروجی","Open output");
            help.Text=help.AccessibleName=DisplayLanguage.Pick("مدیریت هویت و صدور لایسنس","Identity and license issuer");
            language.Text=language.AccessibleName=DisplayLanguage.Pick("English","فارسی");
            Text=Product.Name+DisplayLanguage.Pick("   •   کیت آفلاین مالک","   •   Offline owner kit");AccessibleName=Text;
            hints.SetToolTip(use,DisplayLanguage.Pick("استفاده از لوگوی موجود در راه‌انداز اصلی انتخاب‌شده","Reuse the logo from the trusted executable you selected"));
            hints.SetToolTip(pick,DisplayLanguage.Pick("فقط PNG • حاشیهٔ کاملاً شفاف خودکار حذف می‌شود","PNG only • transparent padding is removed automatically"));
            progress.AccessibleName=DisplayLanguage.Pick("درصد پیشرفت ساخت","Build progress");progress.TabStop=false;
            display.AccessibleName=about.Text;
            foreach(Control c in Controls) {
                if(c==name || c==sub || c==display)continue;
                c.RightToLeft=Direction;
            }
            progress.RightToLeftLayout=!DisplayLanguage.English;
            if(verifier!=null) {
                keyStatus.Text=signer==null?DisplayLanguage.Pick("ورودی عمومی انتخاب شده است.","Public key selected."):
                    DisplayLanguage.Pick("هویت تأیید شد   •   ","Identity verified   •   ")+signer.KeyId.Substring(0,16);
                if(logo!=null)ShowImage(logo);else Ready();
            } else if(logo!=null) ShowImage(logo);
            else SetState(state.Text,false);
            UpdatePreview();
        }
        void SwitchLanguage() {
            if(busy)return;
            if(!DisplayLanguage.Select(!DisplayLanguage.English)) {
                SetState(DisplayLanguage.Pick("ذخیرهٔ زبان ممکن نیست. دسترسی پوشه را بررسی کنید.","Cannot save language. Check folder permissions."),true);return;
            }
            var old=background;
            background=Picture(DisplayLanguage.English?"English":"Opening");
            old.Dispose();
            ApplyLanguage();
            using(var g=CreateGraphics())Fit(g.DpiX,Screen.FromControl(this).WorkingArea);
        }
        void Add(Label label,string caption,Color color,bool rtl) {
            label.Text=caption;label.UseMnemonic=false;label.BackColor=Color.Transparent;
            label.TextAlign=ContentAlignment.MiddleLeft;label.ForeColor=color;label.AutoEllipsis=true;
            label.RightToLeft=rtl?Direction:RightToLeft.No;
            Controls.Add(label);
        }
        void Button(Button button,string caption,int tab,bool primary) {
            button.Text=button.AccessibleName=caption;button.TabIndex=tab;
            button.FlatStyle=FlatStyle.Flat;button.UseVisualStyleBackColor=false;
            button.Cursor=Cursors.Hand;button.BackColor=primary?Sea:Card;
            button.ForeColor=primary?Color.White:Accent;
            button.FlatAppearance.BorderColor=primary?Sea:Edge;
            button.FlatAppearance.MouseOverBackColor=primary?Color.FromArgb(3,83,88):Color.FromArgb(44,64,79);
            button.RightToLeft=Direction;Controls.Add(button);
        }
        int U(float n){return (int)Math.Round(n*scale);}
        void Position(Control c,int x,int y,int w,int h,float size,bool bold) {
            if(DisplayLanguage.English && y>=106 && y<490)x=W-x-w;
            c.Bounds=new Rectangle(U(x),U(y),U(w),U(h));
            if(size>0)c.Font=new Font("Segoe UI",Math.Max(9,size*scale),bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
        }
        internal void Fit(float dpi,Rectangle available) {
            scale=Math.Max(.65f,Math.Min(dpi/96f,Math.Min((available.Width-24f)/W,(available.Height-62f)/H)));
            SuspendLayout();
            ClientSize=new Size(U(W),U(H));
            Position(language,390,25,122,38,15,true);
            Position(name,101,14,281,36,24,true);Position(sub,102,49,281,23,13,true);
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
            using(var b=new LinearGradientBrush(new Rectangle(0,0,ClientSize.Width,U(91)),Card,Color.FromArgb(21,65,69),0f))
                g.FillRectangle(b,0,0,ClientSize.Width,U(90));
            using(var card=new SolidBrush(Card)) {
                g.FillRectangle(card,U(DisplayLanguage.English?456:25),U(106),U(485),U(383));
                g.FillRectangle(card,U(DisplayLanguage.English?27:544),U(106),U(395),U(383));
                g.FillRectangle(card,0,U(510),ClientSize.Width,U(106));
            }
            using(var line=new Pen(Edge))
                g.DrawLine(line,U(DisplayLanguage.English?48:566),U(264),U(DisplayLanguage.English?400:918),U(264));
            if(brand!=null)g.DrawImage(brand,new Rectangle(U(28),U(18),U(54),U(54)));
        }
        void SetState(string text,bool failed) {
            state.ForeColor=failed?Error:Accent;state.Text=state.AccessibleName=text;hints.SetToolTip(state,text);
        }
        void UpdatePreview() {
            if(background==null||display.Width<1)return;
            var prior=display.Image;
            display.Image=Render(display.Width,display.Height);
            if(prior!=null)prior.Dispose();
        }
        void Ready() {
            start.Enabled=!busy && logo!=null && verifier!=null;
            SetState(verifier==null?DisplayLanguage.Pick("فایل عمومی معتبر صادرکننده را انتخاب کنید.","Select a valid issuer public key."):
                (logo==null?DisplayLanguage.Pick("یک تصویر PNG برای شروع برنامه انتخاب کنید.","Choose a startup PNG."):DisplayLanguage.Pick("آمادهٔ ساخت  •  فقط نصب‌کننده و هش آن را به مشتری بدهید.","Ready  •  Share only the installer and its checksum.")),false);
        }
        void ShowImage(byte[] bytes) {
            using(var stream=new MemoryStream(bytes,false))using(var picture=Image.FromStream(stream)) {
                imageStatus.Text=picture.Width+" × "+picture.Height+DisplayLanguage.Pick(" پیکسل مؤثر   •   آیکون برنامه ثابت است"," effective pixels   •   Fixed app icon");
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
                logo=null;imageStatus.Text=DisplayLanguage.Pick("تصویر متناسب با صادرکننده را انتخاب کنید.","Choose a logo for this issuer.");UpdatePreview();
            }
            verifier=selected;original=previous;
            use.Enabled=original!=null;
            keyStatus.Text=DisplayLanguage.Pick("ورودی عمومی خوانده شد. از اصالت منبع آن مطمئن شوید.","Public key loaded. Check that you trust its source.");
            if(original!=null && logo==null) ShowImage(original);
            Ready();
        }
        internal void SelectImage(string file) { ShowImage(Offline.Startup(file)); }
        void Pick(bool identity) {
            using(var dialog=new OpenFileDialog()) {
                dialog.Title=identity?DisplayLanguage.Pick("تأییدکنندهٔ مجوز از منبع مورد اعتماد","Select a verifier from a trusted source"):DisplayLanguage.Pick("تصویر شروع برنامه","Startup image");
                dialog.Filter=identity?"Fast Viewshed|public_key.json;FastViewshed.exe":"PNG|*.png";
                dialog.RestoreDirectory=true;dialog.Multiselect=false;dialog.CheckFileExists=true;
                if(dialog.ShowDialog(this)!=DialogResult.OK)return;
                try {
                    if(identity)SelectPublic(dialog.FileName);else SelectImage(dialog.FileName);
                } catch(Exception ex) {
                    if(identity) {
                        signer=null;verifier=null;original=null;logo=null;use.Enabled=false;UpdatePreview();
                        keyStatus.Text=DisplayLanguage.Pick("فایل معتبر دیگری انتخاب کنید.","Select another valid file.");
                        imageStatus.Text=DisplayLanguage.Pick("تصویر شروع را برای همین صادرکننده از نو انتخاب کنید.","Choose the startup logo for this issuer again.");
                    }
                    else { logo=null;UpdatePreview();imageStatus.Text=DisplayLanguage.Pick("تصویر خوانده نشد.","Unable to read image."); }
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
                window.Text=DisplayLanguage.Pick("پیش‌نمایش  •  ","Preview  •  ")+Product.Name;window.Icon=Icon;window.KeyPreview=true;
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
            } catch(Exception) { SetState(DisplayLanguage.Pick("پوشهٔ خروجی پیدا نشد. مسیر Output کنار ابزار ساخت را بررسی کنید.","Output not found. Check the Output folder next to Build.exe."),true); }
        }
        internal void OpenIssuer() {
            if(busy)return;
            using(var window=new IssuerView(this,signer))window.ShowDialog(this);
        }
        internal void AttachOwner(IssuerVault owner) {
            byte[] publicOnly=Offline.PublicInput(owner.PublicFile);
            IssuerError.Need(IssuerVault.Identity(publicOnly)==owner.KeyId,DisplayLanguage.Pick("هویت انتخاب‌شده تغییر کرده است.","The selected identity has changed."));
            ApplyPublic(publicOnly,null);
            signer=owner;
            keyStatus.Text=DisplayLanguage.Pick("هویت تأیید شد   •   ","Identity verified   •   ")+owner.KeyId.Substring(0,16);
        }
        void SetBusy(bool value) {
            busy=value;
            language.Enabled=choose.Enabled=pick.Enabled=help.Enabled=!value;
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
                        last=output;SetBusy(false);SetState(DisplayLanguage.Pick("آماده شد. «پوشهٔ خروجی» را باز کنید و فقط دو فایل آن را بفرستید.","Complete. Open output and share just the two customer files."),false);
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
