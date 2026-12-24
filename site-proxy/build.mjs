import {readFileSync, writeFileSync, mkdirSync} from 'node:fs';
const entries={'/':['index.html','text/html; charset=utf-8'],'/static/styles.css':['static/styles.css','text/css; charset=utf-8'],'/static/app.js':['static/app.js','text/javascript; charset=utf-8'],'/static/viewer.js':['static/viewer.js','text/javascript; charset=utf-8'],'/static/project-contract.mjs':['static/project-contract.mjs','text/javascript; charset=utf-8']};
const assets=Object.fromEntries(Object.entries(entries).map(([route,[file,type]])=>[route,{type,body:readFileSync(new URL('assets/'+file,import.meta.url),'utf8')}]));
const build=readFileSync(new URL('gateway.mjs',import.meta.url),'utf8')+'\nconst ASSETS='+JSON.stringify(assets)+';\nexport default createGateway(ASSETS);\n';
writeFileSync(new URL('index.mjs',import.meta.url),build);
