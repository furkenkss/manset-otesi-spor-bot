import json
d=json.load(open('match.json'));t=open('template.html').read()
open('proj/index.html','w').write(t.replace('__DATA__',json.dumps(d,ensure_ascii=False)).replace('data-duration="0"','data-duration="%s"'%d['duration']))
