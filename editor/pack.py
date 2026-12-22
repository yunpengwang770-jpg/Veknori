from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import sys,json
root=Path(__file__).parent
with ZipFile(sys.argv[1],'w',ZIP_DEFLATED) as z:
    z.writestr('[Content_Types].xml','''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="json" ContentType="application/json"/><Default Extension="js" ContentType="application/javascript"/>
<Default Extension="vsixmanifest" ContentType="text/xml"/></Types>''')
    z.writestr('extension.vsixmanifest','''<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
<Metadata><Identity Language="en-US" Id="veknori" Version="0.25.0" Publisher="veknori-lab"/>
<DisplayName>Veknori Language</DisplayName><Description xml:space="preserve">Veknori Beta 1</Description>
<Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value="^1.85.0"/></Properties></Metadata>
<Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation><Dependencies/>
<Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets></PackageManifest>''')
    for p in list(root.glob('*.json'))+[root/'extension.js']:
        if p.suffix=='.json':json.loads(p.read_text())
        z.write(p,'extension/'+p.name)
