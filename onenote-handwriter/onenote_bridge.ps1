# Talks to the OneNote desktop app through its own COM interface.
# Only uses what ships with Windows (.NET + OneNote), so nothing needs installing.
# handwriter.py calls this; it is not meant to be run by hand.
param(
    [Parameter(Mandatory)][ValidateSet('list','export','write','text','render','remove','show')][string]$Cmd,
    [string]$Page, [string]$In, [string]$Out, [double]$Scale = 2
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore, WindowsBase
$refs = [Windows.Ink.Stroke].Assembly.Location, [Windows.DependencyObject].Assembly.Location, 'System.Xml'
Add-Type -ReferencedAssemblies $refs -TypeDefinition @'
using System; using System.IO; using System.Text; using System.Xml; using System.Globalization;
using System.Windows.Ink; using System.Windows.Input; using System.Windows.Media;
public static class Bridge {
    static readonly CultureInfo C = CultureInfo.InvariantCulture;
    static double D(string s) { return double.Parse(s, C); }
    static string Esc(string s) {
        var o = new StringBuilder("\"");
        foreach (char c in s) { if (c == '"' || c == '\\') o.Append('\\').Append(c); else if (c < 32) o.AppendFormat("\\u{0:x4}", (int)c); else o.Append(c); }
        return o.Append('"').ToString();
    }
    static XmlElement Child(XmlNode n, string name) { foreach (XmlNode c in n.ChildNodes) if (c.LocalName == name) return (XmlElement)c; return null; }

    // Each line of the input: x y w h penWidth RRGGBB|x,y,p x,y,p ...   (points, 1/72 inch)
    public static string BuildPage(string pageId, string[] lines) {
        var o = new StringBuilder("<?xml version=\"1.0\"?><one:Page xmlns:one=\"http://schemas.microsoft.com/office/onenote/2013/onenote\" ID=\"" + pageId + "\">");
        foreach (var line in lines) {
            if (line.Trim() == "") continue;
            var two = line.Split('|'); var h = two[0].Split(' '); var sp = new StylusPointCollection();
            foreach (var t in two[1].Split(' ')) { var a = t.Split(','); sp.Add(new StylusPoint(D(a[0]) * 96 / 72, D(a[1]) * 96 / 72, float.Parse(a[2], C))); }
            var s = new Stroke(sp); var da = s.DrawingAttributes;
            da.Color = Color.FromRgb(Convert.ToByte(h[5].Substring(0, 2), 16), Convert.ToByte(h[5].Substring(2, 2), 16), Convert.ToByte(h[5].Substring(4, 2), 16));
            da.Width = da.Height = D(h[4]) * 96 / 72; da.FitToCurve = true;
            var sc = new StrokeCollection(); sc.Add(s);
            using (var ms = new MemoryStream()) {
                sc.Save(ms, true);
                o.AppendFormat("<one:InkDrawing><one:Position x=\"{0}\" y=\"{1}\"/><one:Size width=\"{2}\" height=\"{3}\"/><one:Data>{4}</one:Data></one:InkDrawing>", h[0], h[1], h[2], h[3], Convert.ToBase64String(ms.ToArray()));
            }
        }
        return o.Append("</one:Page>").ToString();
    }

    // Everything on the page with its position. Images are saved as files in imgDir.
    public static string Export(string xml, string imgDir) {
        var d = new XmlDocument(); d.LoadXml(xml);
        var ink = new StringBuilder(); var img = new StringBuilder(); var txt = new StringBuilder(); int n = 0;
        foreach (XmlElement k in d.SelectNodes("//*[local-name()='InkDrawing' or local-name()='Image' or local-name()='Outline' or local-name()='Title']")) {
            XmlElement pos = null, size = Child(k, "Size");
            for (XmlNode a = k; a != null && pos == null; a = a.ParentNode) pos = Child(a, "Position");
            string box = "";
            if (pos != null && size != null) box = string.Format("\"x\":{0},\"y\":{1},\"w\":{2},\"h\":{3}", pos.GetAttribute("x"), pos.GetAttribute("y"), size.GetAttribute("width"), size.GetAttribute("height"));
            var data = Child(k, "Data");
            if (k.LocalName == "InkDrawing") {
                if (box == "") continue;
                if (ink.Length > 0) ink.Append(",\n");
                ink.AppendFormat("{{\"id\":\"{0}\",{1},\"strokes\":{2}}}", k.GetAttribute("objectID"), box, data == null ? "[]" : Strokes(data.InnerText));
            } else if (k.LocalName == "Image") {
                // Pictures inside a text box have no position of their own; they are listed under the box instead.
                if (Child(k, "Position") == null || box == "" || data == null) continue;
                if (img.Length > 0) img.Append(",\n");
                img.AppendFormat("{{{0},\"file\":{1}}}", box, Esc(Save(k, imgDir, n++)));
            } else {
                if (txt.Length > 0) txt.Append(",\n");
                txt.AppendFormat("{{\"kind\":\"{0}\"{1},\"items\":[", k.LocalName, box == "" ? "" : "," + box);
                bool first = true;
                foreach (XmlElement e in k.SelectNodes(".//*[local-name()='OE']")) {
                    int depth = 0, cell = 0;
                    for (XmlNode a = e.ParentNode; a != null && a != k; a = a.ParentNode) { if (a.LocalName == "OEChildren") depth++; if (a.LocalName == "Cell") cell++; }
                    if (Child(e, "Table") != null) continue;
                    var pic = Child(e, "Image"); string body;
                    if (pic != null && Child(pic, "Data") != null && Child(pic, "Size") != null) {
                        var z = Child(pic, "Size");
                        body = string.Format("\"w\":{0},\"h\":{1},\"file\":{2}", z.GetAttribute("width"), z.GetAttribute("height"), Esc(Save(pic, imgDir, n++)));
                    } else {
                        var t = new StringBuilder();
                        foreach (XmlNode c in e.ChildNodes) if (c.LocalName == "T") t.Append(c.InnerText);
                        body = "\"text\":" + Esc(t.ToString());
                    }
                    if (!first) txt.Append(','); first = false;
                    txt.AppendFormat("{{\"depth\":{0},\"cell\":{1},{2}}}", depth, cell, body);
                }
                txt.Append("]}");
            }
        }
        return "{\"ink\":[" + ink + "],\n\"images\":[" + img + "],\n\"texts\":[" + txt + "]}";
    }
    static string Save(XmlElement pic, string dir, int n) {
        var f = Path.Combine(dir, "img" + n + "." + (pic.GetAttribute("format") == "" ? "png" : pic.GetAttribute("format")));
        File.WriteAllBytes(f, Convert.FromBase64String(Child(pic, "Data").InnerText));
        return f;
    }
    static string Strokes(string b64) {
        var o = new StringBuilder("[");
        using (var ms = new MemoryStream(Convert.FromBase64String(b64))) {
            foreach (Stroke s in new StrokeCollection(ms)) {
                if (o.Length > 1) o.Append(',');
                var d = s.DrawingAttributes;
                o.AppendFormat(C, "{{\"color\":\"{0:X2}{1:X2}{2:X2}\",\"width\":{3:F3},\"hl\":{4},\"pts\":[", d.Color.R, d.Color.G, d.Color.B, d.Width * 0.75, d.IsHighlighter ? "true" : "false");
                for (int i = 0; i < s.StylusPoints.Count; i++) { var p = s.StylusPoints[i]; o.AppendFormat(C, "{0}[{1:F2},{2:F2},{3:F2}]", i > 0 ? "," : "", p.X * 0.75, p.Y * 0.75, p.PressureFactor); }
                o.Append("]}");
            }
        }
        return o.Append("]").ToString();
    }
}
'@
$utf8 = New-Object Text.UTF8Encoding($false)
$on = New-Object -ComObject OneNote.Application
function Get-PageXml([int]$info) { $x = ''; $on.GetPageContent($Page, [ref]$x, $info); $x }

switch ($Cmd) {
    'list' {
        $x = ''; $on.GetHierarchy('', 4, [ref]$x)
        $d = New-Object Xml.XmlDocument; $d.LoadXml($x)
        $w = $on.Windows.CurrentWindow
        $cur = if ($w) { $w.CurrentPageId } else { '' }
        $rows = foreach ($p in $d.SelectNodes('//*[local-name()="Page"]')) {
            $parts = @(); $bin = $false; $n = $p.ParentNode
            while ($n -is [Xml.XmlElement] -and $n.LocalName -ne 'Notebooks') {
                if ($n.GetAttribute('isRecycleBin') -eq 'true' -or $n.GetAttribute('isInRecycleBin') -eq 'true') { $bin = $true }
                $parts = @($n.GetAttribute('name')) + $parts; $n = $n.ParentNode
            }
            if ($bin) { continue }
            [pscustomobject]@{ id = $p.GetAttribute('ID'); name = $p.GetAttribute('name'); path = ($parts -join ' / '); current = ($p.GetAttribute('ID') -eq $cur) }
        }
        [IO.File]::WriteAllText($Out, (ConvertTo-Json @($rows) -Depth 3), $utf8)
    }
    'export' { [IO.File]::WriteAllText($Out, [Bridge]::Export((Get-PageXml 1), (Split-Path $Out)), $utf8) }
    'write' {
        # Adds ink only; never touches what is already on the page.
        # Out: {before, after} = ink on the page before and after, so new strokes can be identified and verified.
        $before = [Bridge]::Export((Get-PageXml 0), '')
        $on.UpdatePageContent([Bridge]::BuildPage($Page, [IO.File]::ReadAllLines($In)))
        $after = [Bridge]::Export((Get-PageXml 0), '')
        [IO.File]::WriteAllText($Out, '{"before":' + $before + ',"after":' + $after + '}', $utf8)
    }
    'text' {
        # Adds typed (real OneNote) text boxes only. Each input line: x|y|width|fontPt|text  (use \n for a new line).
        # Out: ids of the new text boxes, one per line, so exactly those can be removed later.
        $ids = { $d = New-Object Xml.XmlDocument; $d.LoadXml((Get-PageXml 0)); @($d.SelectNodes('//*[local-name()="Outline"]') | ForEach-Object { $_.GetAttribute('objectID') }) }
        $old = & $ids
        $ns = 'http://schemas.microsoft.com/office/onenote/2013/onenote'
        $o = New-Object Text.StringBuilder
        [void]$o.Append("<?xml version=""1.0""?><one:Page xmlns:one=""$ns"" ID=""$Page"">")
        foreach ($ln in [IO.File]::ReadAllLines($In)) {
            if (-not $ln.Trim()) { continue }
            $f = $ln.Split('|', 5)
            $paras = foreach ($t in $f[4].Split([string[]]@('\n'), [StringSplitOptions]::None)) {
                '<one:OE><one:T><![CDATA[<span style=''font-family:Calibri;font-size:' + $f[3] + 'pt''>' + [Net.WebUtility]::HtmlEncode($t) + '</span>]]></one:T></one:OE>'
            }
            [void]$o.Append('<one:Outline><one:Position x="' + $f[0] + '" y="' + $f[1] + '"/><one:Size width="' + $f[2] + '" height="20"/><one:OEChildren>' + ($paras -join '') + '</one:OEChildren></one:Outline>')
        }
        [void]$o.Append('</one:Page>')
        $on.UpdatePageContent($o.ToString())
        $new = @(& $ids | Where-Object { $old -notcontains $_ })
        [IO.File]::WriteAllText($Out, ($new -join "`n"), $utf8)
    }
    'remove' {
        # Deletes only the exact ink ids listed in $In, one per line (handwriter.py passes ids it created itself).
        foreach ($id in [IO.File]::ReadAllLines($In)) { if ($id.Trim()) { $on.DeletePageContent($Page, $id) } }
    }
    'show' { $on.NavigateTo($Page) }
    'render' {
        # OneNote's own rendering: publish to PDF, then turn each PDF page into a PNG with Windows' PDF renderer.
        $pdf = Join-Path $Out 'onenote.pdf'
        Get-ChildItem $Out -Filter 'onenote*' | Remove-Item -Confirm:$false
        $on.Publish($Page, $pdf, 3, '')
        Add-Type -AssemblyName System.Runtime.WindowsRuntime
        $null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
        $null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
        $asTask = [WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
        $opT = ($asTask | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
        $actT = ($asTask | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
        function Wait-Op($op, $type) { $t = $opT.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(); $t.Result }
        $file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($pdf)) ([Windows.Storage.StorageFile])
        $doc = Wait-Op ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
        for ($i = 0; $i -lt $doc.PageCount; $i++) {
            $pg = $doc.GetPage($i)
            $opts = New-Object Windows.Data.Pdf.PdfPageRenderOptions
            $opts.DestinationWidth = [uint32]($pg.Size.Width * $Scale)
            $mem = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
            $t = $actT.Invoke($null, @($pg.RenderToStreamAsync($mem, $opts))); $t.Wait()
            $st = [IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($mem)
            $fs = [IO.File]::Create((Join-Path $Out ('onenote{0}.png' -f ($i + 1)))); $st.CopyTo($fs); $fs.Close()
            Join-Path $Out ('onenote{0}.png' -f ($i + 1))
        }
    }
}
