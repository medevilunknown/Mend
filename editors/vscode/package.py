"""Build the VS Code extension package.

    python3 editors/vscode/package.py            write build/mend-language-VERSION.vsix
    python3 editors/vscode/package.py FILE.vsix  write somewhere else

A .vsix file is a zip archive with two extra XML files. The same sources always
give the same bytes. Uses only the standard library.
"""
import json
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TYPES = {'.json': 'application/json', '.md': 'text/markdown', '.txt': 'text/plain', '.svg': 'image/svg+xml',
         '.png': 'image/png', '.js': 'application/javascript', '.vsixmanifest': 'text/xml'}


def contents():
    about = json.loads((HERE / 'package.json').read_text(encoding='utf8'))
    files = {f'extension/{p.relative_to(HERE).as_posix()}': p.read_bytes() for p in sorted(HERE.rglob('*'))
             if p.is_file() and p.suffix in TYPES}
    files['extension/LICENSE.txt'] = (ROOT / 'LICENSE').read_bytes()
    files['extension/LICENSE-MIT.txt'] = (ROOT / 'LICENSE-MIT').read_bytes()
    files['extension/EXCEPTION.txt'] = (ROOT / 'EXCEPTION.txt').read_bytes()
    source = about['repository']['url']
    links = {'Source': source, 'Getstarted': source, 'GitHub': source, 'Support': about['bugs']['url'], 'Learn': about['homepage']}
    properties = {'Microsoft.VisualStudio.Code.Engine': about['engines']['vscode'],
                  **{f'Microsoft.VisualStudio.Services.Links.{name}': url for name, url in links.items()}}
    assets = {'Microsoft.VisualStudio.Code.Manifest': 'package.json',
              'Microsoft.VisualStudio.Services.Content.Details': 'README.md',
              'Microsoft.VisualStudio.Services.Content.License': 'LICENSE.txt',
              'Microsoft.VisualStudio.Services.Icons.Default': about['icon']}
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">',
        '<Metadata>',
        f'<Identity Language="en-US" Id={quoteattr(about["name"])} Version={quoteattr(about["version"])} '
        f'Publisher={quoteattr(about["publisher"])}/>',
        f'<DisplayName>{escape(about["displayName"])}</DisplayName>',
        f'<Description xml:space="preserve">{escape(about["description"])}</Description>',
        f'<Tags>{escape(",".join(about["keywords"]))}</Tags>',
        f'<Categories>{escape(",".join(about["categories"]))}</Categories>',
        '<GalleryFlags>Public</GalleryFlags>',
        '<Properties>',
        *(f'<Property Id={quoteattr(k)} Value={quoteattr(v)}/>' for k, v in properties.items()),
        '</Properties>',
        '<License>extension/LICENSE.txt</License>',
        f'<Icon>extension/{escape(about["icon"])}</Icon>',
        '</Metadata>',
        '<Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>',
        '<Dependencies/>',
        '<Assets>',
        *(f'<Asset Type={quoteattr(k)} Path={quoteattr("extension/" + v)} Addressable="true"/>' for k, v in assets.items()),
        '</Assets>',
        '</PackageManifest>',
    ]
    types = ''.join(f'<Default Extension="{suffix}" ContentType="{kind}"/>' for suffix, kind in TYPES.items())
    return about, {
        'extension.vsixmanifest': '\n'.join(lines).encode(),
        '[Content_Types].xml': ('<?xml version="1.0" encoding="utf-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/'
                                f'package/2006/content-types">{types}</Types>').encode(),
        **files}


def main():
    about, files = contents()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / f'build/{about["name"]}-{about["version"]}.vsix'
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as package:
        for name, data in files.items():
            package.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED)  # a fixed date
    print(out)


if __name__ == '__main__':
    main()
