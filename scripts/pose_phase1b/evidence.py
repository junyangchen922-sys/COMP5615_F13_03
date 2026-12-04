"""Assemble actual rendered evidence; no individual image retouching."""
import sys,json,html
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[2];P=Path(sys.argv[1]).resolve();O=P/'visuals';O.mkdir(exist_ok=True)
s=json.loads((P/'comparison/summary.json').read_text());routes=['A_native','B_structure','C_frozen','C_1B']
def board(paths,labels,out,cols=4,crop=None):
 size=800 if crop is None else 750
 canvas=Image.new('RGB',(size*cols,(size+38)*((len(paths)+cols-1)//cols)),'white');d=ImageDraw.Draw(canvas)
 for i,(p,l) in enumerate(zip(paths,labels)):
  im=Image.open(p).convert('RGB')
  if crop:im=im.crop(crop)
  im=im.resize((size,size));x=(i%cols)*size;y=(i//cols)*(size+38);canvas.paste(im,(x,y+38));d.text((x+10,y+10),l,fill='black')
 canvas.save(out)
selected=['open','index-coordinated-40','middle-coordinated-40','thumb-opposition-20','thumb-opposition-30','multi-fist-candidate-50','heldout-asymmetric','heldout-adjacent','heldout-thumb','terminal-roll30']
for name in selected:
 paths=[];labels=[]
 for view in ['palm','side']:
  for r in routes:paths.append(P/'comparison'/name/r/'right'/(view+'.png'));labels.append(f'{name} | {r} | right {view}')
 board(paths,labels,O/(name+'-routes.png'))
for name in ['E_05','F_05','M_05']:
 board([P/'comparison'/name/r/'shaded.png' for r in routes[1:]],routes[1:],O/(name+'-routes.png'),cols=3)
for name in ['thumb-opposition-10','thumb-opposition-20','thumb-opposition-30']:
 paths=[];labels=[]
 for view in ['palm','side']:
  for group in ['actions','weight-trial-v2']:
   for wire in ['', '-cage']:
    paths.append(P/group/name/'registered-images/right'/(view+wire+'.png'));labels.append(f'{group} {name} {view}{wire}')
 board(paths,labels,O/(name+'-weights.png'))
 board(paths[:4],labels[:4],O/(name+'-thenar-zoom.png'),crop=(300,330,550,580))
paths=[P/'actions'/n/'registered-images/right/palm.png' for n in ['open','thumb-open-20','thumb-opposition-10','thumb-opposition-20','thumb-opposition-30','multi-fist-candidate-15','multi-fist-candidate-30','multi-fist-candidate-50']]
board(paths,[p.parents[2].name for p in paths],O/'native-progression.png')
for side in ['left','right']:
 paths=[];labels=[]
 for bone in ['f_index.01','f_index.02','f_index.03']:
  for angle in ['-8','+8']:
   for view in ['palm','side']:
    name=f'scan-{bone}-X-{angle}';paths.append(P/'scans'/name/'overlay'/side/(view+'.png'));labels.append(f'{side} {bone} raw X {angle} {view}')
 board(paths,labels,O/(side+'-native-axis-scan.png'))
style='<style>body{font:17px system-ui;margin:32px;line-height:1.6;color:#192333}img{max-width:100%}table{border-collapse:collapse}td,th{border:1px solid #bcc8d4;padding:7px}a{color:#1366ad}.grid{display:grid;grid-template-columns:repeat(4,minmax(180px,1fr));gap:10px}.board{overflow:auto}.board img{max-width:none;width:1600px}details{margin:20px 0}h2{margin-top:40px}</style>'
def link(path,label):return f'<a href="{html.escape(str(path).replace(chr(92),chr(47)))}">{html.escape(label)}</a>'
def img(path,label):return link(path,f'{label}（原尺寸）')+f'<br><img loading="lazy" src="{path}" alt="{html.escape(label)}">'
parts=['<!doctype html><meta charset="utf-8"><title>Phase 1B 解剖轴与基础动作</title>'+style,'<h1>Phase 1B：方向已修正，自然手形仍未验收</h1><p>默认 UI、默认手模、生产导出均未改动。publication_ready=false。旧 fist 为手背反折压力样本；恢复其低误差不代表自然握拳。</p>','<p>先看原生阶段：以下均为实际 Blender 完整姿态变形。没有新增掌纹、平滑几何、手工描修或改变相机。原生组合角度是候选测试，不是自然姿态真值。</p>',img('visuals/native-progression.png','原生动作进展：拇指凹槽与组合挤压尚存'),'<h2>同条件 A / B_structure / 冻结 C / 新 C</h2><p>上排掌面、下排侧面。每格 800×800，固定相机和尺度；点击查看完整大图。A 是计算参考，不是自然性认证。</p>']
for name in selected:parts+=['<details'+(' open' if name in ['index-coordinated-40','thumb-opposition-20','open'] else '')+'><summary>'+name+'</summary>',img('visuals/'+name+'-routes.png',name),link('comparison/'+name+'/manifest.json','完整旋转、骨长、点位、表面与耗时诊断'),'</details>']
parts+=['<h2>原生方向证据</h2><p>PALMAR=掌侧，DORSAL=背侧。骨架与轴使用 X-RAY 透视叠加，不表示真实可见性；蓝线为完整原生骨架，红线为扫描骨；红/绿/蓝短轴为原生 X/Y/Z。±8°直接写入原生局部控制，不读取 C 配置。</p>']
for side in ['left','right']:parts +=[img('visuals/'+side+'-native-axis-scan.png',side+' 食指 MCP/PIP/DIP 独立扫描')]
parts+=['<h2>逐动作四视图与骨架</h2><p>front 固定看 −Z，palm 固定看 +Z；右手 palm 与左手 front 为掌面。命名是相机编号，掌/背标签以图中标注为准。所有动作保留完整姿态和可重开的 Blender 动画帧。</p>',link('actions/native-review.blend','完整原生动作 Blender 文件'),'<br>',link('actions/manifest.json','动作与帧号 Manifest')]
for rec in json.loads((P/'actions/manifest.json').read_text())['recipes']:
 name=rec['id'];parts += ['<details><summary>'+name+'</summary><div class="grid">']
 for side in ['left','right']:
  for view in ['front','oblique','side','palm']:
   path=f'comparison/{name}/A_native/{side}/{view}.png';parts +=['<div>'+img(path,f'{side} {view}')+link(f'actions/{name}/overlay/{side}/{view}.png','骨架＋掌背标注')+'</div>']
 parts +=['</div>'+link(f'actions/{name}/full-pose.json','完整姿态记录')+'</details>']
parts+=['<h2>121 组原生扫描索引（含中立）</h2><p>每项含左右手四视图。X/Y/Z、正负方向均保留；轴配置中的数值证据可追溯到这些文件。</p>']
for rec in json.loads((P/'scans/manifest.json').read_text())['recipes']:
 name=rec['id'];parts+=['<details><summary>'+name+'</summary><div class="grid">']
 for side in ['left','right']:
  for view in ['front','oblique','side','palm']:parts+=['<div>'+img(f'scans/{name}/overlay/{side}/{view}.png',side+' '+view)+'</div>']
 parts+=['</div></details>']
parts+=['<h2>限定权重试验：未采用</h2><p>只在掌侧拇指根部混合权重区，将至多 25% 的根部权重转给手掌。原顶点和多边形完全不变，姿态不变，仍为 LBS。没有足够视觉改善，不把它当作修复完成。</p>']
for name in ['thumb-opposition-10','thumb-opposition-20','thumb-opposition-30']:parts+=[img('visuals/'+name+'-thenar-zoom.png',name+' 同倍率局部：原始/试验，明暗/基础笼架'),link('visuals/'+name+'-weights.png','完整掌面与侧面图')]
parts+=['<p>网格图是 Multires 0 基础笼架，不是最终高密度表面。左手 20/30° 的两个笼架三角形因变形重新三角化而变化；原始多边形拓扑、顶点坐标和最终高密度三角形一致。</p>',link('weight-native-topology.json','原始拓扑逐项哈希核验'),'<br>',link('weight-trial-validation.json','运行时 LBS 与原生修权结果核验'),'<h2>真实 E/F/M：只复跑诊断</h2><p>三列 B_structure / 冻结 C / 新 C；使用相同旧输入与固定相机。无 A 真值。F 的数值状态不等于视觉通过；E/M 仍失败。</p>']
for name in ['E_05','F_05','M_05']:parts +=[img('visuals/'+name+'-routes.png',name)]
parts+=['<h2>报告、配置与复现</h2>',link('../../docs/demo/POSE_PHASE1B_AXES_AND_BASIC_MOTIONS_2026-09-08.md','详细报告'),'<br>',link('../../scripts/pose_phase1b/README.md','复现入口'),'<br>',link('../../scripts/pose_phase1b/asset_axes.json','逐骨逐手资产轴配置'),'<br>',link('comparison/summary.json','54 组完整诊断'),'<br>',link('route-intersections.json','各路线有限穿插诊断'),'<br>',link('actions-intersections.json','全部原生动作穿插诊断'),'<br>',link('verification.json','保护与校验结果')]
(P/'index.html').write_text('\n'.join(parts),encoding='utf8')
print('Evidence boards and gallery created')
