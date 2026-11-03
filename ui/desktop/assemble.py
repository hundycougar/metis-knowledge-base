import os
L=open('/workspace/metis-desktop-mockup/index.html').read().split('\n')
head='\n'.join(L[0:401])
assert L[401].strip()=='</style>',L[401]
head=head.replace('<title>Metis // desktop (mockup)</title>','<title>Metis // desktop</title>')
head=head.replace('#mockBadge{','#betaBadge{')
extra=open('parts/extra.css').read()
markup='\n'.join(L[401:426])
markup=markup.replace('personal ops · v0.9 mock','personal ops · beta')
markup=markup.replace('<span id="mockBadge" title="All content is fake sample data">MOCKUP: sample data</span>','<span id="betaBadge" title="Desktop view (beta) — live Metis data. The classic view is at /">beta</span>')
markup=markup.replace('</style>',extra+'</style>',1)
assert 'MOCKUP' not in markup and markup.rstrip().endswith('<script>'),markup[-200:]
markup=markup.rstrip()[:-len('<script>')]
rd=lambda f:open('parts/'+f).read()
js1=rd('s1.js')+'\n'+rd('s1_icons.js')
js2=rd('s2.js')+'\n'+rd('s2b.js')
js3=rd('s3a.js')+'\n'+rd('s3b.js')+'\n'+rd('s3d.js')+'\n'+rd('s3e.js')+'\n'+rd('s3f.js')+'\n'+rd('s3c.js')
for s in (js1,js2,js3): assert '</script' not in s
html=head+'\n'+markup+'\n<script>\n'+js1+'\n</script>\n<script>\n'+js2+'\n</script>\n<script>\n'+js3+'\n</script>\n</body>\n</html>\n'
os.makedirs('src/personal_assistant_api/metis_ui_static/desktop',exist_ok=True)
open('src/personal_assistant_api/metis_ui_static/desktop/index.html','w').write(html)
for i,j in enumerate([js1,js2,js3]):open(f'/tmp/dj{i}.js','w').write(j)
print(len(html))
