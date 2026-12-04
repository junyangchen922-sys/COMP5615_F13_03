"""Small product-evidence gallery from actual pipeline outputs."""
import sys,json,html
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[2];P=ROOT/'output/pose-phase2a';V=P/'visuals';V.mkdir(exist_ok=True)
def board(paths,labels,out,cols=3,crop=None):
 cells=[]
 for path,label in zip(paths,labels):
  im=Image.open(path).convert('RGB');im=im.crop(crop) if crop else im;im=im.resize((800,800));tile=Image.new('RGB',(800,838),'white');tile.paste(im,(0,38));ImageDraw.Draw(tile).text((12,12),label,fill='black');cells.append(tile)
 w=800*cols;h=838*((len(cells)+cols-1)//cols);result=Image.new('RGB',(w,h),'white')
 for i,c in enumerate(cells):result.paste(c,((i%cols)*800,(i//cols)*838))
 result.save(out)
for n in ['E_05','F_05','M_05']:
 paths=[P/'results'/n/r/(typ+'.png') for typ in ['shaded','final'] for r in ['B_structure','C_1B','C_2A']];labels=[r+' | '+typ for typ in ['shaded','final'] for r in ['B_structure','C_1B','C_2A']];board(paths,labels,V/(n+'-comparison.png'))
 box={'E_05':(420,320,730,600),'F_05':(350,395,700,745),'M_05':(380,300,730,650)}[n]
 board([P/'results'/n/r/'shaded.png' for r in ['B_structure','C_1B','C_2A']],['B_structure','C_1B','C_2A'],V/(n+'-region.png'),crop=box)
board([P/'ambiguity'/(r+'-'+v+'.png') for v in ['front','oblique'] for r in ['nominal','noisy']],[r+' | '+v for v in ['front','oblique'] for r in ['nominal','noisy']],V/'M-noise-counterexample.png',cols=2)
board([P/'ablations/F_05/scale_depth-shaded.png',P/'surface-order-probe/same_budget_control.png',P/'surface-order-probe/surface_order.png'],['Independent fit','Same-budget no-contact control','Local surface-order probe (rejected)'],V/'F-order-probe.png')
style='<style>body{font:17px system-ui;line-height:1.65;max-width:1500px;margin:30px auto;padding:0 20px;color:#172536}h2{margin-top:45px}img{max-width:100%;height:auto}a{color:#1254a0}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}td,th{padding:9px;border:1px solid #bdc5ce}table{border-collapse:collapse}summary{cursor:pointer}code{background:#eef2f5}</style>'
def img(path,label):return f'<p>{html.escape(label)} · <a href="{path}">原尺寸</a></p><a href="{path}"><img loading="lazy" src="{path}" alt="{html.escape(label)}"></a>'
s=['<!doctype html><meta charset="utf-8"><title>Phase 2A 真实输入证据</title>'+style,'<h1>Phase 2A：真实输入改善与剩余阻塞</h1><p><b>决策 C：</b>共享像素尺度、未标定伪深度与缺失遮挡可信度仍阻塞稳定的完整姿态。没有切换默认 UI/模型/导出。E/F/M 的二维拟合已改善；这不等于三维接触或视觉验收通过。</p><p>本页 C_2A 为 v2a.0：同一双手统一尺度 + 深度置信权重0.1。更强中立先验与局部遮挡次序试验均保留为未采用对照。旧 Phase1B C 完全冻结；没有扩大原生扫描。</p>','<p><a href="../../docs/demo/POSE_PHASE2A_REAL_INPUT_2026-09-08.md">关键根因与决策报告</a> · <a href="../../scripts/pose_phase2a/README.md">代码与复现入口</a> · <a href="verification.json">校验记录</a></p>']
for n in ['E_05','F_05','M_05']:
 s+=['<h2>'+n+'</h2><div class="grid"><div>'+img(f'results/{n}/input.jpg','原图（按保存的扫描清单核实来源）')+'</div><div>'+img(f'results/{n}/C_1B/image-overlay.png','Phase1B预测叠加')+'</div><div>'+img(f'results/{n}/C_2A/image-overlay.png','新方案预测叠加')+'</div></div><p>叠加：红点为原21点估计，蓝/绿为预测，黄线为残差；蓝绿轮廓为每只手的投影外轮廓，包含被另一手遮挡的区域，用于诊断而非最终可见线稿。照片未变形，三倍放大仅用于读点。</p>',img(f'visuals/{n}-comparison.png','三列 B_structure / Phase1B C / C_2A；上排明暗、下排实际SVG的Qt预览。相机、画布与线宽相同。'),'<details><summary>相同裁切区域放大与真实文件</summary>',img(f'visuals/{n}-region.png','相同像素裁切、相同倍率；完整图保留在上方'),'<div class="grid">']
 for r in ['B_structure','C_1B','C_2A']:s+=['<div>'+r+f'<ul><li><a href="results/{n}/{r}/final.svg">实际最终 SVG</a></li><li><a href="results/{n}/{r}/structure.svg">无纹理结构 SVG</a></li><li><a href="results/{n}/{r}/manifest.json">Manifest与逐点残差</a></li><li><a href="results/{n}/{r}/pose.npz">完整蒙皮矩阵</a></li></ul></div>']
 s+=['</div></details>']
s+=['<h2>尺度、深度与先验：单因素证据</h2><p>二维变换往返误差小于 6×10⁻¹⁴ px，未发现 XY 符号或像素映射错误。双手使用同一尺度：E1.088、F1.073、M1.175。全部18份正式SVG成功导出；未降低轮廓拟合标准，也没有生成诊断SVG冒充成功。</p><p><a href="ablation-audit.json">单因素逐轴残差/活动限位/初始化/收敛诊断</a> · <a href="prior-ablation.json">中立先验对照</a> · <a href="candidate-lock.json">v2a.0 冻结</a> · <a href="candidate-stable-lock.json">v2a.1 试验冻结</a></p>','<h2>不能忽略的副作用：M 的噪声反例</h2>',img('visuals/M-noise-counterexample.png','左：原始输入；右：0.5px XY + 3mm伪深度噪声。上排原相机，下排同一附加斜视。附加相机仅用于成对诊断，不用于主对照。'),'<p>投影很接近，拇指与掌部三维姿态仍可明显变化。不是要求还原未知 A，而是当前分支选择不够稳定。更强中立先验也未在新种子验证中消除此问题，未采用。</p><p><a href="ambiguity/counterexample.json">完整反例输入与输出</a> · <a href="robustness.json">第一轮真实留出/噪声</a> · <a href="robustness-stable.json">先验试验的新真实留出/新噪声种子</a></p>','<h2>按需局部表面试验：F，未采用</h2>',img('visuals/F-order-probe.png','固定掌部和双手整体位置，仅允许食指/中指局部关节8°范围调整；另有同预算无约束重启对照。'),'<p>目标来自原图可见前后次序假设，作用于三角形表面点，不是让骨点重合。仅1/3检查区域满足次序，二维RMS变差，因此未采用。射线次序跨度不是穿透深度；没有通过分开双手掩盖问题。</p><p><a href="surface-order-probe/source-annotations.json">原图区域与依据</a> · <a href="surface-order-probe/result.json">重新射线核验与失败结果</a> · <a href="contacts.json">有限相交诊断及局限</a></p>','<h2>少量真实留出结果</h2><p>第一轮E_08/F_08/M_06；发现稳定性问题后用于诊断。先验试验另留出B_07/E_09/F_09，并使用不同噪声种子，避免将已看过的验证数据继续称作新留出。原图、三路线结果及失败状态全部保留。</p>']
for group,names in [('heldout',['E_08','F_08','M_06']),('heldout-stable',['B_07','E_09','F_09'])]:
 for n in names:
  s+=['<details><summary>'+group+' / '+n+'</summary><div class="grid">']
  for r in ['B_structure','C_1B','C_2A']:s+=['<div>'+img(f'{group}/{n}/{r}.png',r)+'</div>']
  s+=['</div>'+f'<a href="{group}/{n}/results.json">原图路径、完整姿态、状态与诊断</a></details>']
s+=['<h2>验证与边界</h2><p>48项相关测试通过。没有雕刻、修权重、改变手模或增加纹理。currentColor、publication_ready=false与可见矢量片段输出保留。单手求解中位约0.122秒，结构投影约13.5秒，两者分开计时。数值通过不代表视觉或产品验收通过。</p>']
(P/'index.html').write_text('\n'.join(s),encoding='utf8');print('Gallery generated')
