using System;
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
