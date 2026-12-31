using System;
using System.IO;
using System.Runtime.InteropServices;

namespace Studio {
    // Match Windows taskbar grouping to the Qt process even though the desktop
    // program is a native launcher and the Qt runtime lives in a private folder.
    internal static class ShellIdentity {
        [StructLayout(LayoutKind.Sequential, Pack=4)]
        struct Key { public Guid Group; public uint Index; }
        [StructLayout(LayoutKind.Explicit,Size=24)]
        struct Variant {
            [FieldOffset(0)] public ushort Type;
            [FieldOffset(8)] public IntPtr Data;
        }
        [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IPropertyStore {
            void GetCount(out uint count);
            void GetAt(uint n,out Key key);
            void GetValue(ref Key key,out Variant value);
            void SetValue(ref Key key,ref Variant value);
            void Commit();
        }
        [DllImport("shell32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,PreserveSig=false)]
        static extern void SHGetPropertyStoreFromParsingName(string path,IntPtr context,uint mode,
            ref Guid iid, [MarshalAs(UnmanagedType.Interface)] out IPropertyStore storage);
        [DllImport("ole32.dll")]
        static extern int PropVariantClear(ref Variant value);
        // EXE names stay stable across upgrades and restores. Ask Explorer to
        // reread these specific items only, without clearing any global cache.
        [DllImport("shell32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
        static extern void SHChangeNotify(int change,uint flags,
            [MarshalAs(UnmanagedType.LPWStr)] string item,IntPtr unused);
        internal static void NotifyItem(string path,bool removed=false) {
            if(!Product.Windows)return;
            const int UpdateItem=0x2000, DeleteItem=0x0004;
            const uint PathW=0x0005, FlushNoWait=0x2000;
            try { SHChangeNotify(removed?DeleteItem:UpdateItem,PathW|FlushNoWait,path,IntPtr.Zero); }
            catch(Exception) {
                // Shell notifications are advisory. The completed registration
                // must not be rolled back just because Explorer is unavailable.
            }
        }
        // The automation interface rejected a valid Persian install path. Keep
        // both directions of the link contract in UTF-16 via IShellLinkW.
        [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IWideLink {
            void GetPath([Out,MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder text,int size,IntPtr info,uint flags);
            void GetIDList(out IntPtr items);
            void SetIDList(IntPtr items);
            void GetDescription([Out,MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder text,int size);
            void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetWorkingDirectory([Out,MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder text,int size);
            void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetArguments([Out,MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder text,int size);
            void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string text);
            void GetHotkey(out ushort value);
            void SetHotkey(ushort value);
            void GetShowCmd(out int value);
            void SetShowCmd(int value);
            void GetIconLocation([Out,MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder text,int size,out int index);
            void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string text,int index);
            void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string text,uint reserved);
            void Resolve(IntPtr parent,uint flags);
            void SetPath([MarshalAs(UnmanagedType.LPWStr)] string path);
        }
        static IWideLink NewLink() {
            var shell=Type.GetTypeFromCLSID(new Guid("00021401-0000-0000-C000-000000000046"),true);
            return (IWideLink)Activator.CreateInstance(shell);
        }
        internal static bool Matches(string file,string target,string args,string icon=null) {
            var link=NewLink();
            try {
                ((System.Runtime.InteropServices.ComTypes.IPersistFile)link).Load(file,0);
                var path=new System.Text.StringBuilder(1024);
                var flags=new System.Text.StringBuilder(32768);
                link.GetPath(path,path.Capacity,IntPtr.Zero,4);
                link.GetArguments(flags,flags.Capacity);
                if(!String.Equals(path.ToString(),target,StringComparison.OrdinalIgnoreCase) ||
                    flags.ToString()!=args)return false;
                if(icon==null)return true;
                var image=new System.Text.StringBuilder(1024);
                int index;
                link.GetIconLocation(image,image.Capacity,out index);
                // The shell may omit an explicit icon when the target itself
                // supplies the default group at index zero.
                string location=image.Length==0?target:Environment.ExpandEnvironmentVariables(image.ToString());
                return index==0 && String.Equals(location,icon,StringComparison.OrdinalIgnoreCase);
            } catch(COMException) {return false;}
            finally {Marshal.FinalReleaseComObject(link);}
        }
        internal static void CreateLink(string file,string target,string args,string folder,string icon) {
            Product.LocalOnly(file);
            Product.Check(!File.Exists(file)&&!Directory.Exists(file),"نام ورودی شروع از قبل رزرو شده است.");
            string temporary=Path.Combine(Path.GetDirectoryName(file),".fvs-"+Guid.NewGuid().ToString("N")+".lnk");
            var link=NewLink();
            try {
                try {
                    link.SetPath(target);
                    if(args.Length!=0)link.SetArguments(args);
                    link.SetWorkingDirectory(folder);
                    link.SetIconLocation(icon,0);
                    link.SetDescription(Product.Name);
                    ((System.Runtime.InteropServices.ComTypes.IPersistFile)link).Save(temporary,true);
                } finally {Marshal.FinalReleaseComObject(link);}
                Product.Check(Matches(temporary,target,args,icon),"مسیر کامل ثبت‌شده در منوی شروع با محل نصب تطبیق ندارد.");
                Product.CommitFile(temporary,file);
            } finally {
                if(File.Exists(temporary)&&!Product.Reparse(temporary)&&Matches(temporary,target,args))File.Delete(temporary);
            }
        }
        internal static void Assign(string path) {
            var iid=typeof(IPropertyStore).GUID;
            var key=new Key { Group=new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), Index=5 };
            IPropertyStore store;
            SHGetPropertyStoreFromParsingName(path,IntPtr.Zero,2,ref iid,out store);
            try {
                var value=new Variant {Type=31,Data=Marshal.StringToCoTaskMemUni(Product.AppId)};
                try { store.SetValue(ref key,ref value);store.Commit(); }
                finally {Marshal.FreeCoTaskMem(value.Data);}
                Variant actual;
                store.GetValue(ref key,out actual);
                try {
                    Product.Check(actual.Type==31 && Marshal.PtrToStringUni(actual.Data)==Product.AppId,
                        "شناسهٔ برنامه در منوی شروع ثبت نشد.");
                } finally { PropVariantClear(ref actual); }
            } finally { Marshal.FinalReleaseComObject(store); }
        }
    }
}
