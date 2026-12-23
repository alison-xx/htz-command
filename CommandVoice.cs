using System;
using System.IO;
using System.Media;
using System.Speech.Synthesis;
using System.Threading;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using System.Diagnostics;
using System.Reflection;
[assembly: AssemblyTitle("幻唐志指挥语音")]
[assembly: AssemblyDescription("幻唐志 · 指挥席 战术口令播放器")]
[assembly: AssemblyVersion("1.0.0.0")]
class CommandVoice {
 static string root=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"对局");
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern IntPtr FindWindow(string cls,string title);
 static bool RoomOpen(){
   string config=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"YY.local.txt");
   if(!File.Exists(config))return false;
   string title=File.ReadAllText(config,Encoding.UTF8).Trim();
   return title.Length>0 && FindWindow(null,title)!=IntPtr.Zero;
 }
 static bool Live(){return RoomOpen() && FindWindow(null,"幻唐志 · 指挥席")!=IntPtr.Zero;}
 static SpeechSynthesizer Make(){
   var s=new SpeechSynthesizer();foreach(var v in s.GetInstalledVoices())if(v.Enabled && v.VoiceInfo.Culture.Name=="zh-CN"){s.SelectVoice(v.VoiceInfo.Name);break;}
   s.Volume=74;s.Rate=3;return s;
 }
 static MemoryStream Voice(SpeechSynthesizer s,string phrase){
   var wav=new MemoryStream();s.SetOutputToWaveStream(wav);s.Speak(phrase);s.SetOutputToNull();wav.Position=0;return wav;
 }
 static void log(string s){File.AppendAllText(Path.Combine(root,"YY播放.log"),DateTime.Now.ToString("MM-dd HH:mm:ss ")+s+Environment.NewLine,Encoding.UTF8);}
 [STAThread]static void Main(string[] a){
  Directory.CreateDirectory(root);
  if(a.Length==1 && a[0]=="--selftest"){
    using(var s=Make())using(var w=Voice(s,"第一回合，先看一速。")){log("静音自检 "+s.Voice.Name+" "+w.Length+" bytes");}return;
  }
  bool first;using(var mutex=new Mutex(true,@"Local\HTZVoiceSender.v1",out first)){
   if(!first)return;
   using(var s=Make()){
    string path=Path.Combine(root,"YY口令.txt");DateTime last=DateTime.UtcNow;
    log("播放器启动 "+s.Voice.Name);int idle=0;
    var icon=new NotifyIcon();icon.Icon=System.Drawing.SystemIcons.Information;icon.Text="指挥席 · YY 战斗口令";icon.Visible=true;
    bool stop=false;var menu=new ContextMenu();menu.MenuItems.Add("退出指挥语音",(o,e)=>stop=true);icon.ContextMenu=menu;
    while(!stop){
     Application.DoEvents();Thread.Sleep(120);
     try{
      if(!Live()){if(++idle>90)break;continue;}idle=0;
      var stamp=File.GetLastWriteTimeUtc(path);if(stamp<=last)continue;last=stamp;
      if((DateTime.UtcNow-stamp).TotalSeconds>4 || new FileInfo(path).Length>580)continue;
      string text=File.ReadAllText(path,Encoding.UTF8).Trim();
      if(text!="指挥席语音测试，听到请回一声" && !Regex.IsMatch(text,@"^第[0-9]{1,3}回合。[一-龥0-9，。]{2,110}$"))continue;
      using(var w=Voice(s,text))using(var output=new SoundPlayer(w)){
       if(!Live()||File.GetLastWriteTimeUtc(path)!=stamp)continue;
       output.PlaySync();log("已播放 "+text);
      }
     }catch(Exception e){log(e.GetType().Name);}
    }
    icon.Visible=false;icon.Dispose();log("播放器已停止");
   }
  }
 }
}
