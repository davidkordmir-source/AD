// Narrow, read-only import of resources 101 and 102 used by the original launcher.
// The existing application is mapped as DATA only. It is never executed.
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Drawing;
using System.Drawing.Imaging;
using System.Web.Script.Serialization;

namespace Studio370 {
    internal static class Branding {
        const int Limit = 32 * 1024 * 1024;
        [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
        static extern IntPtr LoadLibraryExW(string file, IntPtr reserved, uint flags);
        [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
        static extern IntPtr FindResourceW(IntPtr file, IntPtr name, IntPtr kind);
        [DllImport("kernel32.dll")] static extern IntPtr LoadResource(IntPtr file, IntPtr data);
        [DllImport("kernel32.dll")] static extern IntPtr LockResource(IntPtr resource);
        [DllImport("kernel32.dll")] static extern uint SizeofResource(IntPtr file, IntPtr resource);
        [DllImport("kernel32.dll")] static extern bool FreeLibrary(IntPtr file);

        public static byte[] Resource(string path, int id) {
            path = Path.GetFullPath(path);
            Product.LocalOnly(path);
            Product.Check((id == 101 || id == 102) && File.Exists(path) &&
                String.Equals(Path.GetFileName(path), "FastViewshed.exe", StringComparison.OrdinalIgnoreCase),
                "Select the FastViewshed.exe from an existing licensed installation.");
            var module = LoadLibraryExW(path, IntPtr.Zero, 0x22);
            Product.Check(module != IntPtr.Zero, "Unable to open the existing launcher as a data file.");
            try {
                var info = FindResourceW(module, (IntPtr)id, (IntPtr)10);
                Product.Check(info != IntPtr.Zero, "Original logo or public verification key is missing.");
                uint size = SizeofResource(module, info);
                Product.Check(size > 0 && size <= (id == 101 ? Limit : 8192), "Invalid resource size.");
                var data = LockResource(LoadResource(module, info));
                Product.Check(data != IntPtr.Zero, "Cannot read launcher resource.");
                var bytes = new byte[size];
                Marshal.Copy(data, bytes, 0, (int)size);
                return bytes;
            } finally { FreeLibrary(module); }
        }
        public static byte[] PublicOnly(byte[] input) {
            Product.Check(input.Length <= 8192, "Public key file is too large.");
            var serializer = new JavaScriptSerializer { MaxJsonLength = 8192, RecursionLimit = 3 };
            Dictionary<string, object> values;
            try {
                values = serializer.Deserialize<Dictionary<string, object>>(Product.Utf8.GetString(input).TrimStart('\ufeff'));
                Product.Check(values.Count == 5 && values["version"] is int && (int)values["version"] == 1
                     && (string)values["product"] == "FastViewshed" && (string)values["algorithm"] == "RSA3072-SHA256",
                     "Unknown key format.");
                string n = (string)values["modulus"], e = (string)values["exponent"];
                byte[] modulus = Convert.FromBase64String(n), exponent = Convert.FromBase64String(e);
                Product.Check(modulus.Length == 384 && (modulus[0] & 128) != 0 && (modulus[383] & 1) == 1
                     && exponent.Length > 0 && exponent.Length <= 4 && exponent[0] != 0 &&
                     (exponent[exponent.Length-1] & 1) == 1 && (exponent.Length > 1 || exponent[0] > 1)
                     && Convert.ToBase64String(modulus) == n && Convert.ToBase64String(exponent) == e,
                     "Invalid public key.");
                // Serialize only the five approved public fields. Never copy input files wholesale.
                return Product.Utf8.GetBytes(serializer.Serialize(new {
                    version = 1, product = "FastViewshed", algorithm = "RSA3072-SHA256", modulus = n, exponent = e
                }));
            } catch (Exception) {
                throw new InvalidDataException("Use only the original FastViewshed public_key.json. No key was created or replaced.");
            }
        }
        public static byte[] Logo(byte[] bytes) {
            Product.Check(bytes.Length >= 33 && bytes.Length <= Limit &&
                BitConverter.ToString(bytes, 0, 8) == "89-50-4E-47-0D-0A-1A-0A" &&
                Encoding.ASCII.GetString(bytes, 12, 4) == "IHDR", "Choose a PNG logo.");
            int width = System.Net.IPAddress.NetworkToHostOrder(BitConverter.ToInt32(bytes,16));
            int height = System.Net.IPAddress.NetworkToHostOrder(BitConverter.ToInt32(bytes,20));
            Product.Check(width > 0 && height > 0 && (long)width * height <= 24000000L, "Logo exceeds 24 megapixels.");
            using (var source = new MemoryStream(bytes, false))
            using (var img = Image.FromStream(source, true, true))
            using (var clean = new Bitmap(width, height, PixelFormat.Format32bppArgb))
            using (var buffer = new MemoryStream()) {
                Product.Check(img.RawFormat.Guid == ImageFormat.Png.Guid && width == img.Width && height == img.Height,
                              "Invalid PNG.");
                using (var graphics = Graphics.FromImage(clean)) graphics.DrawImageUnscaled(img, 0, 0);
                clean.Save(buffer, ImageFormat.Png);
                Product.Check(buffer.Length <= Limit, "The PNG logo is too large.");
                return buffer.ToArray();
            }
        }
        // Standard Win32 .res records, accepted by the Windows .NET C# compiler.
        static void Record(BinaryWriter writer, ushort type, ushort id, byte[] value) {
            writer.Write(value.Length);
            writer.Write(32);
            writer.Write((ushort)0xffff); writer.Write(type);
            writer.Write((ushort)0xffff); writer.Write(id);
            writer.Write(0); writer.Write((ushort)(type == 0 ? 0 : 0x1030));
            writer.Write((ushort)0); writer.Write(0); writer.Write(0);
            writer.Write(value);
            while ((writer.BaseStream.Position & 3) != 0) writer.Write((byte)0);
        }
        static void Align(BinaryWriter w) {
            while ((w.BaseStream.Position & 3) != 0) w.Write((byte)0);
        }
        static byte[] Node(string key, ushort type, byte[] value, params byte[][] children) {
            using (var buffer = new MemoryStream())
            using (var w = new BinaryWriter(buffer)) {
                w.Write((ushort)0);
                w.Write((ushort)(value.Length / (type == 1 ? 2 : 1)));
                w.Write(type);
                w.Write(Encoding.Unicode.GetBytes(key+"\0")); Align(w);
                w.Write(value);
                foreach(var child in children) { Align(w); w.Write(child); }
                int length = checked((int)buffer.Length);
                buffer.Position = 0;
                w.Write(checked((ushort)length));
                return buffer.ToArray();
            }
        }
        static byte[] Field(string key, string text) {
            return Node(key,1,Encoding.Unicode.GetBytes(text+"\0"));
        }
        static byte[] VersionInfo() {
            byte[] empty = new byte[0];
            byte[] fixedInfo;
            using (var data = new MemoryStream())
            using (var w = new BinaryWriter(data)) {
                foreach (uint value in new uint[]{0xfeef04bd, 0x10000, 0x30007, 0, 0x30007, 0,
                            0x3f, 0, 0x40004, 1, 0, 0, 0}) w.Write(value);
                fixedInfo=data.ToArray();
            }
            return Node("VS_VERSION_INFO",0,fixedInfo,
                Node("StringFileInfo",1,empty,
                    Node("040904B0",1,empty, Field("FileDescription","Fast Viewshed Studio Ultra"),
                        Field("FileVersion","3.7.0.0"), Field("ProductVersion","3.7.0"),
                        Field("ProductName","Fast Viewshed Studio Ultra"),Field("OriginalFilename","FastViewshed.exe"))),
                Node("VarFileInfo",1,empty,Node("Translation",0,new byte[]{9,4,0xb0,4})));
        }
        // Windows shell images and splash RCDATA 101 come from the same selected PNG.
        // The group contains transparent square PNG icons at common shell resolutions.
        static byte[] LogoIcon(byte[] png) {
            int[] sizes={16,24,32,48,64,128,256};
            var images=new List<byte[]>();
            using(var input=new MemoryStream(png,false))
            using(var src=Image.FromStream(input,true,true)) {
                foreach(int size in sizes) {
                    using(var image=new Bitmap(size,size,PixelFormat.Format32bppArgb))
                    using(var buffer=new MemoryStream()) {
                        using(var graphics=Graphics.FromImage(image)) {
                            graphics.Clear(Color.Transparent);
                            graphics.InterpolationMode=System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                            graphics.PixelOffsetMode=System.Drawing.Drawing2D.PixelOffsetMode.HighQuality;
                            double scale=Math.Min((double)size/src.Width,(double)size/src.Height);
                            int w=Math.Max(1,(int)Math.Round(src.Width*scale));
                            int h=Math.Max(1,(int)Math.Round(src.Height*scale));
                            graphics.DrawImage(src,new Rectangle((size-w)/2,(size-h)/2,w,h));
                        }
                        image.Save(buffer,ImageFormat.Png);
                        images.Add(buffer.ToArray());
                    }
                }
            }
            using(var data=new MemoryStream())
            using(var writer=new BinaryWriter(data)) {
                writer.Write((ushort)0);writer.Write((ushort)1);writer.Write((ushort)images.Count);
                int offset=6+16*images.Count;
                for(int i=0;i<images.Count;++i) {
                    byte dimension=(byte)(sizes[i]==256?0:sizes[i]);
                    writer.Write(dimension);writer.Write(dimension);writer.Write((ushort)0);
                    writer.Write((ushort)1);writer.Write((ushort)32);
                    writer.Write(images[i].Length);writer.Write(offset);offset+=images[i].Length;
                }
                foreach(byte[] image in images)writer.Write(image);
                return data.ToArray();
            }
        }
        public static byte[] Win32Resource(byte[] ico, byte[] png, byte[] pub) {
            Product.Check(ico.Length>=22 && BitConverter.ToUInt32(ico,0)==65536,"Missing installer icon.");
            ico=LogoIcon(png);
            using (var data = new MemoryStream())
            using (var w = new BinaryWriter(data))
            using (var group = new MemoryStream())
            using (var g = new BinaryWriter(group)) {
                Record(w, 0, 0, new byte[0]);
                Product.Check(ico.Length >= 22 && BitConverter.ToUInt32(ico,0) == 65536, "Invalid icon.");
                ushort count = BitConverter.ToUInt16(ico,4);
                Product.Check(count > 0 && count <= 64 && ico.Length >= 6 + count*16, "Invalid icon count.");
                g.Write(ico, 0, 6);
                for (ushort i=1;i<=count;i++) {
                    int offset = 6 + (i-1)*16;
                    int size = BitConverter.ToInt32(ico, offset+8), start = BitConverter.ToInt32(ico, offset+12);
                    Product.Check(size > 0 && start >= 6 + count*16 && (long)size+start <= ico.Length, "Invalid icon image.");
                    byte[] image = new byte[size];
                    Buffer.BlockCopy(ico, start, image, 0, size);
                    Record(w, 3, i, image);
                    g.Write(ico, offset, 12); g.Write(i);
                }
                Record(w, 14, 1, group.ToArray());
                Record(w, 10, 101, png);
                Record(w, 10, 102, pub);
                Record(w, 16, 1, VersionInfo());
                return data.ToArray();
            }
        }
    }
}
