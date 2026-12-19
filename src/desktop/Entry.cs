using System;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;
using System.Drawing;
using System.Diagnostics;
using System.Reflection;
using System.Net;
using System.Threading;
using System.Text;
using System.Security.Cryptography;
[assembly:AssemblyTitle("研集工作台")]
[assembly:AssemblyVersion("0.7.1.0")]
class Entry {
 static string root=AppDomain.CurrentDomain.BaseDirectory,baseDir=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
 static string install=Path.Combine(baseDir,@"Programs\Yanji07"),data=Path.Combine(baseDir,@"Yanji07\Projects"),cfg=Path.Combine(root,"storage.txt"),exe="研集 v0.7.exe";
 static bool setup,quiet;
 static string Full(string value){
  var x=value.Trim();
  if(x.Length<4||x[1]!=':'||x[2]!='\\')throw new Exception("请使用本机磁盘上的独立文件夹。");
  var p=Path.GetFullPath(x).TrimEnd('\\');
  if(p.Length<4)throw new Exception("请选择子目录。");return p;
 }
 static string Hash(string s){
  using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(Encoding.UTF8.GetBytes(Full(s).ToLowerInvariant()))).Replace("-","").ToLowerInvariant();
 }
 static void Link(string name,string target,string args){
  dynamic sh=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
  dynamic l=sh.CreateShortcut(name+".lnk");l.IconLocation=target+",0";l.TargetPath=target;l.Arguments=args;l.WorkingDirectory=Path.GetDirectoryName(target);l.Save();
 }
 static bool carry=true;
 static string oldData;
 static void Apply(bool links){
  install=Full(install);data=Full(data);
  if((install+"\\").StartsWith(data+"\\",StringComparison.OrdinalIgnoreCase)||(data+"\\").StartsWith(install+"\\",StringComparison.OrdinalIgnoreCase))throw new Exception("请将程序与项目放到互相独立的文件夹。");
  if(setup&&Directory.Exists(install)&&Directory.GetFileSystemEntries(install).Length!=0)throw new Exception("安装位置已有文件，请另选空文件夹。");
  if(!setup){
   var si=new ProcessStartInfo(Path.Combine(root,@"runtime\python.exe"),"-B -X utf8 migrate.py \""+install+"\" \""+oldData+"\" \""+data+"\" "+(carry?"copy":"switch")){WorkingDirectory=root,CreateNoWindow=true,UseShellExecute=false};
   using(var p=Process.Start(si)){p.WaitForExit();if(p.ExitCode!=0)throw new Exception("无法完成复制。请确认原目录可读，目标目录为空、可写且互不嵌套。原文件已保留。");}
  }
  if(setup){
  Directory.CreateDirectory(install);Directory.CreateDirectory(data);
  using(new FileStream(Path.Combine(data,Guid.NewGuid().ToString("N")),FileMode.CreateNew,FileAccess.Write,FileShare.None,1,FileOptions.DeleteOnClose)){}
  if(setup){
   using(var zip=new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"),ZipArchiveMode.Read)){
    foreach(var e in zip.Entries){
     var path=Path.GetFullPath(Path.Combine(install,e.FullName));
     if(!path.StartsWith(install+"\\",StringComparison.OrdinalIgnoreCase))throw new IOException();
     Directory.CreateDirectory(Path.GetDirectoryName(path));if(e.Name!="")e.ExtractToFile(path);
    }
   }
  }
  File.WriteAllText(Path.Combine(install,"storage.txt"),data,Encoding.UTF8);
  }
  if(links){
   var target=Path.Combine(install,exe);
   Link(Path.Combine(install,"安装与存储"),target,"--settings");
   Link(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.StartMenu),"研集 · 安装与存储"),target,"--settings");
   Link(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"研集 v0.7"),target,"");
  }
 }
 static TextBox Pick(Form f,int y,string label,string path,bool enabled){
  f.Controls.Add(new Label{Left=26,Top=y,Width=520,Height=25,Text=label});
  var t=new TextBox{Left=26,Top=y+26,Width=428,Text=path,ReadOnly=!enabled};
  var b=new Button{Left=462,Top=y+23,Width=85,Height=33,Text="浏览…",Enabled=enabled};
  b.Click+=(s,e)=>{using(var d=new FolderBrowserDialog{Description=label,SelectedPath=t.Text})if(d.ShowDialog()==DialogResult.OK)t.Text=d.SelectedPath;};
  f.Controls.Add(t);f.Controls.Add(b);return t;
 }
 static bool Settings(){
  using(var f=new Form{Text="研集 v0.7",Font=new Font("Microsoft YaHei UI",10),BackColor=Color.White,Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath),ClientSize=new Size(576,452),StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false}){
   f.Controls.Add(new PictureBox{Left=26,Top=17,Width=50,Height=50,Image=f.Icon.ToBitmap(),SizeMode=PictureBoxSizeMode.Zoom});
   f.Controls.Add(new Label{Left=88,Top=21,Height=45,Width=470,Font=new Font("Microsoft YaHei UI",18,FontStyle.Bold),ForeColor=Color.FromArgb(10,95,80),Text=setup?"安装研集工作台":"安装与存储"});
   var a=Pick(f,77,"程序位置"+(setup?"（请选择空文件夹）":""),install,true);
   var b=Pick(f,151,"项目位置（数据库与已归档原件）",data,true);
   var copy=new CheckBox{Left=26,Top=226,Height=31,Width=535,Text="更换项目位置时，复制现有数据库和已归档原件到空目录",Checked=true,Visible=!setup};
   f.Controls.Add(copy);
   f.Controls.Add(new Label{Left=26,Top=265,Width=520,Height=75,ForeColor=Color.DimGray,Text=setup?"程序与数据分开保存。首次安装可选择已有的研集 v0.7 项目目录。安装完成后，可在首页更改两个位置。":"先保存并关闭所有旧页面。程序迁移请选空目录。取消勾选可切换工作区。保留旧目录，未归档的原件可能需要重新关联。"});
   var ok=new Button{Left=362,Top=375,Width=185,Height=45,BackColor=Color.FromArgb(8,105,86),ForeColor=Color.White,FlatStyle=FlatStyle.Flat,Text=setup?"安装并启动":"保存并启动"};
   f.Controls.Add(ok);f.AcceptButton=ok;
   ok.Click+=(s,e)=>{try{ok.Enabled=false;ok.Text="正在准备…";ok.Refresh();install=a.Text;data=b.Text;carry=copy.Checked;Apply(true);f.DialogResult=DialogResult.OK;}catch(Exception x){MessageBox.Show(x.Message,"研集");ok.Text="重试";ok.Enabled=true;}};
   return f.ShowDialog()==DialogResult.OK;
  }
 }
 static bool Ready(string url,string hash){
  try{var req=WebRequest.CreateHttp(url+"/alive");req.Proxy=null;req.Timeout=800;
   using(var r=req.GetResponse())using(var rd=new StreamReader(r.GetResponseStream())){
    string s=rd.ReadToEnd();return s.Contains("yanji-07-public")&&s.Contains(hash);
   }
  }catch(WebException){return false;}
 }
 [STAThread]static int Main(string[] args){
  Application.EnableVisualStyles();
  try{
   setup=Assembly.GetExecutingAssembly().GetManifestResourceNames().Length>0;
   quiet=args.Length>0&&args[0].StartsWith("--check");
   if(setup){
    if(args.Length==3&&args[0]=="--install-local"){quiet=true;install=args[1];data=args[2];Apply(true);return 0;}
    if(quiet&&args.Length==3){install=args[1];data=args[2];Apply(false);return 0;}
    if(Settings())Process.Start(Path.Combine(install,exe));return 0;
   }
   install=root;
   if(File.Exists(cfg))data=Full(File.ReadAllText(cfg));
   oldData=data;
   if(args.Length>0&&args[0]=="--settings"){
    using(var only=new Mutex(false,"Local\\YanjiSettings071")){
     if(!only.WaitOne(0))return 0;
     try{if(!Settings())return 0;}finally{only.ReleaseMutex();}
    }
    Process.Start(Path.Combine(install,exe));return 0;
   }
   if(!Directory.Exists(data))throw new Exception("项目目录不可用，请检查磁盘或打开配置存储位置。");
   string hash=Hash(data);
   int port=20000+Convert.ToInt32(Hash(Full(root)+"\\"+hash).Substring(0,6),16)%28000;
   string url="http://127.0.0.1:"+port;
   using(var m=new Mutex(false,"Local\\Yanji07_"+port)){
    try{if(!m.WaitOne(35000))throw new Exception("启动超时。");}catch(AbandonedMutexException){}
    try{
     if(!Ready(url,hash)){
      var si=new ProcessStartInfo(Path.Combine(root,@"runtime\python.exe"),"-B -X utf8 service.py --serve"){WorkingDirectory=root,CreateNoWindow=true,UseShellExecute=false};
      si.EnvironmentVariables["YANJI_DATA"]=data;si.EnvironmentVariables["YANJI_PORT"]=port.ToString();
      using(var p=Process.Start(si)){
       for(int n=0;!Ready(url,hash);n++){if(p.HasExited||n>120)throw new Exception("服务启动失败，请检查安装文件、项目目录及端口 "+port+"。");Thread.Sleep(240);}
      }
     }
     if(!quiet)Process.Start(new ProcessStartInfo(url+"/"){UseShellExecute=true});
    }finally{m.ReleaseMutex();}
   }return 0;
  }catch(Exception x){if(!quiet)MessageBox.Show(x.Message,"研集 v0.7");return 1;}
 }
}
