const vscode=require('vscode');
const assert=require('assert');
const fs=require('fs');
exports.run=async()=>{
 const doc=await vscode.workspace.openTextDocument({language:'veknori',content:'fn twice x:int -> int x 2 * end\nfn main -> int\n csv.\n @tw\nend'});
 const ext=vscode.extensions.getExtension('veknori-lab.veknori');
 assert(ext);await ext.activate();
 for(const [line,expected] of [[2,'csv.cell'],[3,'@twice']]){
  const list=await vscode.commands.executeCommand('vscode.executeCompletionItemProvider',doc.uri,doc.lineAt(line).range.end);
  assert(list.items.some(i=>i.label===expected),expected);
 }
 fs.writeFileSync(process.env.VKN_HOST_LOG,'PASS VS Code '+vscode.version+' extension activation and completions csv.cell @twice\n');
};
