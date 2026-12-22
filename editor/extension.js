const words='fn use end if else while read hasinput say write print bytes same file.read file.create text.join text.trim text.int text.of csv.parse csv.rows csv.columns csv.cell json.quote json.get'.split(' ');
function labels(source){
  const found = new Set(words);
  for(const m of source.matchAll(/^\s*fn\s+([A-Za-z]\w*)/gm)) found.add('@'+m[1]);
  for(const m of source.matchAll(/(?:^|\s)=([A-Za-z]\w*)/gm)) found.add(m[1]);
  return Array.from(found);
}
function activate(context) {
  const v=require('vscode');
  context.subscriptions.push(v.languages.registerCompletionItemProvider('veknori',{
    provideCompletionItems(doc,pos){
      const start=doc.lineAt(pos.line).text.slice(0,pos.character).match(/[@.\w]*$/)[0];
      return labels(doc.getText()).filter(w=>w.startsWith(start)).map(w=>{
        const item=new v.CompletionItem(w,w.includes('.')||w.startsWith('@')?v.CompletionItemKind.Function:v.CompletionItemKind.Text);
        item.range=new v.Range(pos.translate(0,-start.length),pos);
        return item;
      });
    }
  },'.','@'));
}
module.exports={activate,labels};
