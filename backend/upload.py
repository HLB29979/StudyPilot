"""多源文件上传与知识提取 + 鸿蒙风格前端"""

from __future__ import annotations
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse

from api.models import ExtractResponse, KnowledgePoint, Relation
from api.extract import extract_knowledge_from_text
from api.parser import extract_text

router = APIRouter(prefix="/api", tags=["upload"])

MAX_FILE_SIZE = 50 * 1024 * 1024

SUPPORTED_EXTENSIONS = {".pptx", ".ppt", ".docx", ".doc", ".pdf", ".md", ".txt"}


@router.post("/upload", response_model=ExtractResponse)
async def upload_file(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="未选择文件")
    ext = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式 {ext}")
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="文件超过 50MB")
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="文件为空")
    try:
        text = extract_text(content, file.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"无法解析文件: {str(e)}")
    if not text.strip():
        raise HTTPException(status_code=422, detail="该文件中未检测到文字内容")
    try:
        return await extract_knowledge_from_text(text, subject=file.filename)
    except Exception:
        return ExtractResponse(
            subject=file.filename or "未识别",
            knowledge_points=[
                KnowledgePoint(id="k1", title="(演示) 知识点1", description="文件中检测到的概念", difficulty=1),
                KnowledgePoint(id="k2", title="(演示) 知识点2", description="文件中检测到的概念", difficulty=2),
            ],
            relations=[Relation(source="k2", target="k1", type="prerequisite")],
        )


@router.get("/upload", response_class=HTMLResponse)
async def upload_page():
    return _PAGE_HTML


_PAGE_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>多源知识获取 - StudyPilot</title>
<script src="https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
<script>
async function exportOutline(fmt){
  const d = window._lastMergeData;
  if(!d||!d.knowledge_points||!d.knowledge_points.length){alert('请先生成知识体系');return}

  const btn = fmt==='md'?document.querySelector('.btn-export-md'):document.querySelector('.btn-export-docx');
  const orig = btn.textContent;
  btn.disabled = true;

  // 显示加载遮罩
  showLoadingOverlay();

  try{
    const r = await fetch('/api/export/outline',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({
        subject: d.subject,
        knowledge_points: d.knowledge_points,
        relations: d.relations,
        format: fmt,
      })
    });
    if(!r.ok){const e=await r.json();throw new Error(e.detail||'导出失败')}

    // 下载文件
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = d.subject+'-知识提纲.'+(fmt==='md'?'md':'docx');
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    // 延迟清理，确保下载启动
    setTimeout(()=>{
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    }, 2000);
  }catch(e){
    alert('导出失败: '+(e.message||e));
  }finally{
    btn.disabled=false;
    btn.textContent=orig;
    hideLoadingOverlay();
  }
}

/* ===== 加载遮罩 ===== */
function showLoadingOverlay(){
  const o = document.createElement('div');
  o.id = 'loadingOverlay';
  o.innerHTML = `
    <div class="lo-bg"></div>
    <div class="lo-box">
      <div class="lo-book">
        <div class="bk"></div>
        <div class="pg"></div>
        <div class="eye-l"></div><div class="eye-r"></div>
        <div class="mouth"></div>
        <div class="lo-sparkles"><span>✨</span><span>⭐</span><span>💫</span></div>
      </div>
      <div class="lo-text">📝 笔记生成中<span class="lo-dots">...</span></div>
      <div class="lo-hint">小书本正在努力整理知识点 <span class="lo-wave">📖</span></div>
    </div>`;
  document.body.appendChild(o);
  let i=0;
  o._dotInterval = setInterval(()=>{
    const d=o.querySelector('.lo-dots');
    if(d){i++;d.textContent='.'.repeat((i%3)+1)}
  },600);
}
function hideLoadingOverlay(){
  const o=document.getElementById('loadingOverlay');
  if(o){clearInterval(o._dotInterval);o.remove()}
}
</script>
<style>
:root {
  --primary: #007dff;
  --primary-light: #e8f2ff;
  --primary-bg: #f0f7ff;
  --accent: #00b4d8;
  --bg: #f5f6f8;
  --card-bg: #fff;
  --text: #1a1a2e;
  --text2: #6b7280;
  --text3: #9ca3af;
  --border: #e5e7eb;
  --radius: 12px;
  --radius-lg: 16px;
  --shadow: 0 1px 3px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04);
  --shadow-lg: 0 4px 20px rgba(0,0,0,0.08);
  --tag-bg: #e8f2ff;
  --tag-text: #007dff;
  --success: #10b981;
  --error: #ef4444;
}
*{box-sizing:border-box;margin:0;padding:0}
body{
  font-family:-apple-system,"HarmonyOS Sans","PingFang SC","Noto Sans SC","Microsoft YaHei",sans-serif;
  background:var(--bg);color:var(--text);min-height:100vh;overflow-x:hidden;
  position:relative;
}
/* 装饰背景 */
body::before{
  content:'';position:fixed;width:500px;height:500px;
  background:radial-gradient(circle,rgba(0,125,255,0.04) 0%,transparent 70%);
  top:-150px;left:-150px;pointer-events:none;z-index:0;
}
body::after{
  content:'';position:fixed;width:600px;height:600px;
  background:radial-gradient(circle,rgba(0,180,216,0.04) 0%,transparent 70%);
  bottom:-200px;right:-200px;pointer-events:none;z-index:0;
}
/* 侧边装饰圈 */
.side-l,.side-r{position:fixed;top:0;height:100%;width:120px;pointer-events:none;z-index:0;overflow:hidden}
.side-l{left:0}
.side-r{right:0}
.side-c{position:absolute;border-radius:50%;border:1.5px solid rgba(0,125,255,0.06)}
.side-l .c1{width:80px;height:80px;top:15%;left:20px}
.side-l .c2{width:120px;height:120px;top:40%;left:-20px;border-color:rgba(0,125,255,0.04)}
.side-l .c3{width:60px;height:60px;bottom:25%;left:40px;border-color:rgba(0,180,216,0.06)}
.side-r .c1{width:100px;height:100px;top:20%;right:10px}
.side-r .c2{width:70px;height:70px;top:55%;right:40px;border-color:rgba(0,180,216,0.05)}
.side-r .c3{width:140px;height:140px;bottom:15%;right:-30px;border-color:rgba(0,125,255,0.03)}
/* 点阵 */
.dots{
  position:fixed;pointer-events:none;z-index:0;
  background-image:radial-gradient(circle,rgba(0,125,255,0.06) 1px,transparent 1px);
  background-size:16px 16px;
}
.dots.dl{bottom:80px;left:40px;width:100px;height:100px}
.dots.dr{top:100px;right:60px;width:80px;height:80px;background-size:14px 14px;background-image:radial-gradient(circle,rgba(0,180,216,0.05) 1px,transparent 1px)}

.app-wrap{position:relative;z-index:1;min-height:100vh}

/* Header */
.header{
  background:rgba(255,255,255,0.85);backdrop-filter:blur(16px);
  border-bottom:1px solid var(--border);padding:16px 0;position:sticky;top:0;z-index:50;
}
.header-inner{max-width:1000px;margin:0 auto;padding:0 24px;display:flex;align-items:center;justify-content:space-between}
.h-left{display:flex;align-items:center;gap:14px}
.h-logo{
  width:36px;height:36px;
  background:linear-gradient(135deg,var(--primary),var(--accent));
  border-radius:10px;display:flex;align-items:center;justify-content:center;
  color:#fff;font-size:18px;font-weight:700;
  box-shadow:0 2px 8px rgba(0,125,255,0.25);
}
.header h1{font-size:20px;font-weight:600}
.badge{font-size:12px;background:var(--primary-light);color:var(--primary);padding:2px 10px;border-radius:12px;font-weight:400;margin-left:8px}
.h-intro{font-size:13px;color:var(--text3)}

/* 吉祥物区 */
.mascot-wrap{max-width:1000px;margin:24px auto 0;padding:0 24px}
.mascot-card{
  background:linear-gradient(135deg,var(--primary-light),#f0faff);
  border:1px solid rgba(0,125,255,0.1);border-radius:20px;
  padding:24px 32px;display:flex;align-items:center;gap:20px;
  box-shadow:0 2px 12px rgba(0,125,255,0.06);
}
.m-avatar{
  flex-shrink:0;width:64px;height:64px;border-radius:18px;
  background:linear-gradient(135deg,var(--primary),var(--accent));
  display:flex;align-items:center;justify-content:center;font-size:28px;
  box-shadow:0 4px 12px rgba(0,125,255,0.2);transition:transform .3s;
}
.m-avatar:hover{transform:scale(1.05)rotate(-3deg)}
.m-text{flex:1}
.m-text .greeting{font-size:16px;font-weight:600}
.m-text .greeting .hl{color:var(--primary)}
.m-text .msg{font-size:13px;color:var(--text2);margin-top:2px;line-height:1.5}
.m-badge{
  flex-shrink:0;padding:6px 14px;border-radius:20px;
  background:rgba(255,255,255,0.7);border:1px solid rgba(0,125,255,0.1);
  font-size:12px;color:var(--primary);font-weight:500;display:flex;align-items:center;gap:6px;
}
.m-dot{width:6px;height:6px;background:var(--success);border-radius:50%;animation:pulse 2s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}

/* Container */
.container{max-width:1000px;margin:0 auto;padding:24px}

.add-row{display:flex;gap:12px;margin-bottom:24px;flex-wrap:wrap}
.add-btn{
  padding:10px 22px;border-radius:var(--radius);
  border:1.5px dashed var(--border);background:var(--card-bg);color:var(--text2);
  cursor:pointer;font-size:14px;font-weight:500;transition:all .25s;
  display:flex;align-items:center;gap:8px;box-shadow:var(--shadow);
}
.add-btn:hover{
  border-color:var(--primary);color:var(--primary);background:var(--primary-bg);
  box-shadow:var(--shadow-lg);transform:translateY(-1px);
}
.add-btn .icon{font-size:18px}

/* Source cards */
.src-list{display:flex;flex-direction:column;gap:16px;margin-bottom:24px}
.src-card{
  background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius-lg);
  padding:20px 24px;box-shadow:var(--shadow);transition:all .25s;
}
.src-card:hover{box-shadow:var(--shadow-lg);border-color:rgba(0,125,255,0.12)}
.src-card .head{display:flex;align-items:center;gap:10px;margin-bottom:14px}
.src-card .head .ficon{font-size:22px}
.src-card .head .nm{font-weight:600;font-size:15px;flex:1}
.src-card .head .nm .sn{font-weight:400;font-size:12px;color:var(--text3);margin-left:6px}
.st{font-size:12px;padding:3px 12px;border-radius:10px;white-space:nowrap}
.st.pd{background:#f3f4f6;color:var(--text3)}
.st.ld{background:var(--primary-light);color:var(--primary)}
.st.dn{background:#ecfdf5;color:var(--success)}
.st.er{background:#fef2f2;color:var(--error)}
.del-btn{background:none;border:none;color:var(--text3);cursor:pointer;font-size:18px;padding:4px 8px;border-radius:8px;transition:all .2s}
.del-btn:hover{color:var(--error);background:#fef2f2}

/* File drop */
.fdrop{
  border:1.5px dashed var(--border);border-radius:var(--radius);
  padding:28px 20px;text-align:center;cursor:pointer;transition:all .25s;
  background:#fafbfc;position:relative;
}
.fdrop:hover{border-color:var(--primary);background:var(--primary-bg)}
.fdrop .di{font-size:32px;margin-bottom:6px}
.fdrop .dt{font-size:14px;color:var(--text2)}
.fdrop .dt strong{color:var(--primary)}
.fdrop .dh{font-size:12px;color:var(--text3);margin-top:4px}
.fdrop input{position:absolute;inset:0;opacity:0;cursor:pointer}

.finfo{display:none;align-items:center;gap:10px;padding:10px 14px;background:#fafbfc;border-radius:var(--radius);margin-bottom:12px;font-size:14px}
.finfo.sh{display:flex}
.finfo .fi{font-size:16px}
.finfo .fn{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500}
.finfo .ft{font-size:11px;padding:2px 8px;border-radius:6px;background:#f3f4f6;color:var(--text3)}
.finfo .fs{color:var(--text3);font-size:13px}

/* Textarea */
.ta textarea{
  width:100%;padding:14px 16px;border-radius:var(--radius);
  background:#fafbfc;border:1.5px solid var(--border);color:var(--text);
  font-size:14px;font-family:inherit;resize:vertical;min-height:90px;
  outline:none;transition:border .2s,background .2s;
}
.ta textarea:focus{border-color:var(--primary);background:#fff;box-shadow:0 0 0 3px rgba(0,125,255,0.08)}
.ta textarea::placeholder{color:var(--text3)}

.acts{display:flex;gap:8px;margin-top:12px}
.btn-p{
  padding:8px 20px;border-radius:8px;border:none;
  background:var(--primary);color:#fff;font-weight:500;font-size:13px;
  cursor:pointer;transition:all .2s;
}
.btn-p:hover{opacity:.9;box-shadow:0 2px 8px rgba(0,125,255,.3)}
.btn-p:disabled{opacity:.5;cursor:not-allowed;box-shadow:none}

/* Preview */
.pv{display:none;margin-top:14px;padding-top:14px;border-top:1px solid var(--border)}
.pv.sh{display:block}
.pv .stx{font-size:13px;color:var(--text3);margin-bottom:8px}
.pv .stx strong{color:var(--text2)}
.tags{display:flex;flex-wrap:wrap;gap:6px}
.tag{padding:4px 12px;border-radius:8px;background:var(--tag-bg);color:var(--tag-text);font-size:13px}
.tag .df{color:rgba(0,125,255,0.5);margin-left:4px;font-size:11px}

.err{display:none;color:var(--error);font-size:13px;margin-top:8px;padding:8px 12px;background:#fef2f2;border-radius:8px}
.err.sh{display:block}

/* Merge */
.ms{display:none}
.ms.sh{display:block}
.mbw{text-align:center;margin:32px 0 16px}
.mb{
  padding:14px 44px;border-radius:14px;border:none;
  background:linear-gradient(135deg,var(--primary),var(--accent));color:#fff;
  font-size:16px;font-weight:600;cursor:pointer;transition:all .3s;
  box-shadow:0 4px 20px rgba(0,125,255,.3);position:relative;overflow:hidden;
}
.mb::after{content:'';position:absolute;inset:0;background:linear-gradient(135deg,transparent 40%,rgba(255,255,255,.1) 60%,transparent 80%);transition:transform .6s;transform:translateX(-100%)}
.mb:hover::after{transform:translateX(100%)}
.mb:hover{transform:translateY(-2px);box-shadow:0 8px 28px rgba(0,125,255,.4)}
.mb:disabled{opacity:.5;cursor:not-allowed;transform:none;box-shadow:0 2px 8px rgba(0,0,0,.1)}
.mb:disabled::after{display:none}

/* Result */
.mr{display:none;margin-top:32px}
.mr.sh{display:block}
.rh{display:flex;align-items:center;gap:12px;margin-bottom:4px}
.rh h2{font-size:20px;font-weight:600}
.rh .sb{font-size:13px;background:var(--tag-bg);color:var(--tag-text);padding:3px 14px;border-radius:20px;font-weight:400}
.rs{color:var(--text3);font-size:14px;margin-bottom:20px}
.rs strong{color:var(--text2)}
.ga{
  background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius-lg);
  height:400px;margin-bottom:20px;box-shadow:var(--shadow);overflow:hidden;position:relative;
}
.grid{
  display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px;margin-bottom:40px;
}
.kpc{
  background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius);
  padding:14px 18px;box-shadow:var(--shadow);transition:all .2s;
}
.kpc:hover{box-shadow:var(--shadow-lg);transform:translateY(-2px);border-color:rgba(0,125,255,.15)}
.kpc .ki{font-size:11px;color:var(--text3);margin-bottom:2px}
.kpc .kt{font-weight:600;font-size:15px}
.kpc .kd{font-size:13px;color:var(--text2);margin-top:4px;line-height:1.45}
.kpc .kl{display:inline-block;margin-top:8px;font-size:11px;padding:2px 10px;border-radius:6px;background:#f3f4f6;color:var(--text3)}

/* Empty */
.emp{text-align:center;padding:60px 24px;color:var(--text3)}
.emp .bi{font-size:52px;margin-bottom:12px;opacity:.6}
.emp .ti{font-size:16px;color:var(--text2);margin-bottom:4px}
.emp .de{font-size:13px}

/* Spinner */
.sp{display:inline-block;width:14px;height:14px;border:2px solid rgba(0,125,255,.2);border-top-color:var(--primary);border-radius:50%;animation:spin .7s linear infinite;vertical-align:middle;margin-right:6px}
@keyframes spin{to{transform:rotate(360deg)}}

/* Footer */
/* Legend */
.graph-wrap{position:relative;margin-bottom:20px}
.graph-legend{
  display:flex;align-items:center;gap:12px;flex-wrap:wrap;
  padding:10px 16px;background:#fafbfc;border:1px solid var(--border);
  border-top:none;border-radius:0 0 var(--radius-lg) var(--radius-lg);
  font-size:12px;color:var(--text3);
}
.lg-item{display:flex;align-items:center;gap:5px}
.lg-dot{width:10px;height:10px;border-radius:50%;display:inline-block;flex-shrink:0}
.lg-line{width:20px;height:0;border-top:2.5px solid;display:inline-block;flex-shrink:0}
.lg-line.dashed{border-top-style:dashed}
.lg-divider{width:1px;height:16px;background:var(--border);margin:0 2px}

/* Export */
.export-section{display:none;margin:24px 0 32px;padding:20px 24px;background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius-lg);box-shadow:var(--shadow);text-align:center}
.export-section.sh{display:block}
.export-hint{font-size:13px;color:var(--text3);margin-bottom:14px}
.export-actions{display:flex;gap:12px;justify-content:center;flex-wrap:wrap}
.btn-export{padding:12px 28px;border-radius:10px;border:none;font-size:14px;font-weight:600;cursor:pointer;transition:all .25s;display:flex;align-items:center;gap:8px}
.btn-export-md{background:var(--primary-bg);color:var(--primary);border:1.5px solid rgba(0,125,255,.2)}
.btn-export-md:hover{background:var(--primary-light);border-color:var(--primary);box-shadow:0 2px 12px rgba(0,125,255,.15);transform:translateY(-1px)}
.btn-export-docx{background:#f0f7ff;color:#2b579a;border:1.5px solid rgba(43,87,154,.2)}
.btn-export-docx:hover{background:#e0edff;border-color:#2b579a;box-shadow:0 2px 12px rgba(43,87,154,.15);transform:translateY(-1px)}
.btn-export:disabled{opacity:.5;cursor:not-allowed;transform:none}

/* === Difficulty Chart === */
.dc-wrap{background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius-lg);padding:20px 24px;margin-bottom:20px;box-shadow:var(--shadow)}
.dc-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:16px}
.dc-title{font-weight:600;font-size:15px;display:flex;align-items:center;gap:8px}
.dc-title .dc-badge{font-size:11px;font-weight:400;background:var(--primary-light);color:var(--primary);padding:2px 10px;border-radius:10px}
.dc-sub{font-size:12px;color:var(--text3)}
.dc-body{display:flex;flex-direction:column;gap:8px}
.dc-row{display:flex;align-items:center;gap:10px}
.dc-lb{width:75px;font-size:12px;color:var(--text2);text-align:right;flex-shrink:0}
.dc-bar-wrap{flex:1;height:22px;background:#f3f4f6;border-radius:11px;overflow:hidden;position:relative}
.dc-bar{height:100%;border-radius:11px;transition:width .8s cubic-bezier(.22,1,.36,1);min-width:2px}
.dc-cn{width:28px;font-size:13px;font-weight:600;color:var(--text);text-align:center;flex-shrink:0}
.dc-pct{font-size:11px;color:var(--text3);width:36px;flex-shrink:0}

/* Loading Overlay */
.lo-bg{position:fixed;inset:0;background:rgba(255,255,255,.7);backdrop-filter:blur(6px);z-index:999}
.lo-box{position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);z-index:1000;text-align:center}
/* 可爱小书 */
.lo-book{position:relative;width:80px;height:70px;margin:0 auto 18px;animation:lo-float 2s ease-in-out infinite}
.lo-book .bk{position:absolute;left:50%;transform:translateX(-50%);width:64px;height:48px;border-radius:4px 12px 12px 4px;background:linear-gradient(135deg,var(--primary),var(--accent));box-shadow:0 4px 20px rgba(0,125,255,.25)}
.lo-book .bk::after{content:'';position:absolute;left:50%;top:-5px;transform:translateX(-50%);width:12px;height:6px;background:rgba(255,255,255,.3);border-radius:3px 3px 0 0}
.lo-book .pg{position:absolute;left:50%;transform:translateX(-42%);width:52px;height:40px;top:6px;background:#fff;border-radius:2px 8px 8px 2px}
.lo-book .pg::after{content:'📝';position:absolute;font-size:16px;top:50%;left:50%;transform:translate(-50%,-50%)}
.lo-book .eye-l,.lo-book .eye-r{position:absolute;width:6px;height:6px;background:var(--text);border-radius:50%;top:18px;animation:lo-blink 3s ease-in-out infinite}
.lo-book .eye-l{left:18px}
.lo-book .eye-r{left:40px}
.lo-book .mouth{position:absolute;width:8px;height:4px;border-bottom:2px solid var(--text);border-radius:0 0 4px 4px;left:50%;transform:translateX(-50%);top:28px}
@keyframes lo-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
@keyframes lo-blink{0%,8%,100%{transform:scaleY(1)}4%{transform:scaleY(.1)}}
.lo-sparkles{position:absolute;width:100%;height:100%;top:0;left:0;pointer-events:none}
.lo-sparkles span{position:absolute;font-size:12px;animation:lo-sparkle 2s ease-in-out infinite}
.lo-sparkles span:nth-child(1){top:-8px;left:8px;animation-delay:0s}
.lo-sparkles span:nth-child(2){top:-2px;right:4px;animation-delay:.6s;font-size:9px}
.lo-sparkles span:nth-child(3){bottom:-2px;left:2px;animation-delay:1.2s;font-size:10px}
@keyframes lo-sparkle{0%,100%{opacity:0;transform:scale(.5)rotate(0deg)}50%{opacity:1;transform:scale(1)rotate(15deg)}}
.lo-text{font-size:22px;font-weight:700;color:var(--text);margin-bottom:4px}
.lo-dots{font-weight:300}
.lo-hint{font-size:14px;color:var(--text3);margin-top:4px}
.lo-wave{display:inline-block;animation:lo-wave 1.8s ease-in-out infinite}
@keyframes lo-wave{0%,100%{transform:rotate(0deg)}25%{transform:rotate(15deg)}75%{transform:rotate(-10deg)}}
@media(max-width:640px){.lo-text{font-size:18px}.lo-book{transform:scale(.8)}}

/* Exercise Section */
.exercise-section{display:none;margin:24px 0 20px;background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius-lg);padding:24px;box-shadow:var(--shadow)}
.exercise-section.sh{display:block}
.ex-header{margin-bottom:18px}
.ex-title{font-size:18px;font-weight:600}
.ex-hint{font-size:13px;color:var(--text3);margin-top:4px}
.ex-types{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:10px;margin-bottom:18px}
.ex-type{display:flex;flex-direction:column;align-items:center;gap:4px;padding:18px 12px 14px;border:2px solid var(--border);border-radius:var(--radius);cursor:pointer;transition:all .25s;background:#fafbfc;user-select:none}
.ex-type:hover{border-color:rgba(0,125,255,.25);background:var(--primary-bg)}
.ex-type.sel{border-color:var(--primary);background:var(--primary-light);box-shadow:0 0 0 3px rgba(0,125,255,.1)}
.et-icon{font-size:28px}
.et-name{font-weight:600;font-size:14px}
.et-desc{font-size:11px;color:var(--text3)}
.ex-count-row{display:flex;align-items:center;gap:12px;margin-bottom:18px;padding:12px 16px;background:#fafbfc;border-radius:var(--radius)}
.ex-count-label{font-size:14px;color:var(--text2);white-space:nowrap}
.ex-count-row input[type=range]{flex:1;accent-color:var(--primary);height:6px;cursor:pointer}
.ex-count-val{font-size:15px;font-weight:600;color:var(--primary);min-width:40px;text-align:center}
.ex-diff-row{display:flex;align-items:center;gap:12px;margin-bottom:18px;padding:12px 16px;background:#fafbfc;border-radius:var(--radius)}
.ex-diff-options{display:flex;gap:8px;flex-wrap:wrap}
.ex-diff-tag{padding:6px 16px;border-radius:10px;font-size:13px;font-weight:500;cursor:pointer;transition:all .2s;border:1.5px solid var(--border);background:#fff;color:var(--text2);user-select:none}
.ex-diff-tag:hover{border-color:rgba(0,125,255,.25);background:var(--primary-bg)}
.ex-diff-tag.sel{border-color:var(--primary);background:var(--primary-light);color:var(--primary);box-shadow:0 0 0 3px rgba(0,125,255,.1)}
.ex-actions{text-align:center}
.btn-ex-generate{padding:14px 40px;border-radius:14px;border:none;background:linear-gradient(135deg,var(--primary),var(--accent));color:#fff;font-size:16px;font-weight:600;cursor:pointer;transition:all .3s;box-shadow:0 4px 20px rgba(0,125,255,.3)}
.btn-ex-generate:hover{transform:translateY(-2px);box-shadow:0 8px 28px rgba(0,125,255,.4)}
.btn-ex-generate:disabled{opacity:.5;cursor:not-allowed;transform:none;box-shadow:none}

/* Exercise Result */
.ex-result{display:none;margin:20px 0 24px}
.ex-result.sh{display:block}
.erh{display:flex;align-items:center;gap:12px;margin-bottom:4px}
.erh h2{font-size:20px;font-weight:600}
.er-sub{font-size:13px;background:var(--tag-bg);color:var(--tag-text);padding:3px 14px;border-radius:20px;font-weight:400}
.er-info{color:var(--text3);font-size:14px;margin-bottom:16px}
.er-list{display:flex;flex-direction:column;gap:14px;margin-bottom:20px}
.eq-card{background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius-lg);padding:20px 24px;box-shadow:var(--shadow);transition:all .2s}
.eq-card:hover{box-shadow:var(--shadow-lg)}
.eq-head{display:flex;align-items:center;gap:8px;margin-bottom:10px}
.eq-num{width:28px;height:28px;border-radius:50%;background:var(--primary);color:#fff;display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:600;flex-shrink:0}
.eq-type{font-size:11px;padding:2px 10px;border-radius:8px;background:var(--tag-bg);color:var(--tag-text);font-weight:500}
.eq-diff{font-size:11px;padding:2px 10px;border-radius:8px;background:#f3f4f6;color:var(--text3)}
.eq-question{font-size:15px;line-height:1.6;margin-bottom:8px}
.eq-question code{background:#f3f4f6;padding:1px 6px;border-radius:4px;font-size:13px}
.eq-options{display:flex;flex-direction:column;gap:4px;margin:8px 0 10px;padding-left:8px}
.eq-option{font-size:14px;color:var(--text2);padding:4px 10px;border-radius:6px;transition:background .15s}
.eq-option:hover{background:#fafbfc}
.eq-toggle{background:none;border:none;color:var(--primary);font-size:13px;cursor:pointer;padding:6px 0;font-weight:500}
.eq-toggle:hover{opacity:.8}
.eq-answer{display:none;margin-top:8px;padding:14px 16px;background:#ecfdf5;border:1px solid #d1fae5;border-radius:var(--radius)}
.eq-answer.sh{display:block}
.eq-answer .ea-label{font-weight:600;color:#059669;font-size:13px;margin-bottom:4px}
.eq-answer .ea-text{font-size:14px;line-height:1.5;color:var(--text)}
.eq-answer .ea-exp{font-size:13px;color:var(--text2);margin-top:6px;padding-top:6px;border-top:1px solid #d1fae5}

.er-empty{text-align:center;padding:40px;color:var(--text3)}

@media(max-width:640px){
  .ex-types{grid-template-columns:repeat(2,1fr)}
  .eq-card{padding:16px}
}

/* Study Plan */
.sp-section{display:none;margin:24px 0 20px;background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius-lg);padding:24px;box-shadow:var(--shadow)}
.sp-section.sh{display:block}
.sp-header{margin-bottom:18px}
.sp-title{font-size:18px;font-weight:600}
.sp-hint{font-size:13px;color:var(--text3);margin-top:4px}
.sp-row{display:flex;align-items:center;gap:12px;margin-bottom:18px;padding:12px 16px;background:#fafbfc;border-radius:var(--radius);flex-wrap:wrap}
.sp-date-input{padding:8px 14px;border:1.5px solid var(--border);border-radius:8px;font-size:14px;font-family:inherit;outline:none;background:#fff;color:var(--text);flex:1;min-width:140px;transition:border .2s}
.sp-date-input:focus{border-color:var(--primary);box-shadow:0 0 0 3px rgba(0,125,255,.08)}
.sp-depth-options{display:flex;gap:8px}
.sp-depth-tag{padding:5px 14px;border-radius:8px;font-size:12px;font-weight:500;cursor:pointer;transition:all .2s;border:1.5px solid var(--border);background:#fff;color:var(--text2);user-select:none}
.sp-depth-tag:hover{border-color:rgba(0,125,255,.2);background:var(--primary-bg)}
.sp-depth-tag.sel{border-color:var(--primary);background:var(--primary-light);color:var(--primary)}

.sp-result{display:none;margin:20px 0 24px}
.sp-result.sh{display:block}
.spr-header{display:flex;align-items:center;gap:12px;margin-bottom:4px}
.spr-header h2{font-size:20px;font-weight:600}
.spr-sub{font-size:13px;background:var(--tag-bg);color:var(--tag-text);padding:3px 14px;border-radius:20px;font-weight:400}
.spr-info{color:var(--text3);font-size:14px;margin-bottom:16px}
.sp-day-list{display:flex;flex-direction:column;gap:12px;margin-bottom:20px}
.sp-day-card{background:var(--card-bg);border:1px solid var(--border);border-radius:var(--radius-lg);overflow:hidden;box-shadow:var(--shadow);transition:all .2s}
.sp-day-card:hover{box-shadow:var(--shadow-lg)}
.sp-day-head{display:flex;align-items:center;gap:12px;padding:14px 20px;background:linear-gradient(135deg,var(--primary-light),#f0faff);cursor:pointer;border-bottom:1px solid transparent;transition:all .2s;user-select:none}
.sp-day-head:hover{background:linear-gradient(135deg,#e0f0ff,#e8f5ff)}
.sp-day-num{width:32px;height:32px;border-radius:10px;background:var(--primary);color:#fff;display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:700;flex-shrink:0}
.sp-day-date{font-size:13px;color:var(--text3);flex-shrink:0}
.sp-day-title{flex:1;font-weight:600;font-size:15px}
.sp-day-dur{font-size:12px;color:var(--primary);background:rgba(0,125,255,.08);padding:3px 12px;border-radius:8px;flex-shrink:0}
.sp-day-arrow{font-size:14px;color:var(--text3);transition:transform .3s;flex-shrink:0}
.sp-day-head.open .sp-day-arrow{transform:rotate(180deg)}
.sp-day-body{display:none;padding:16px 20px 20px;border-top:1px solid var(--border)}
.sp-day-body.open{display:block}
.sp-day-section-title{font-size:13px;font-weight:600;color:var(--text2);margin-bottom:8px}
.sp-day-kps{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px}
.sp-day-kp{padding:4px 12px;border-radius:8px;background:var(--tag-bg);color:var(--tag-text);font-size:13px}
.sp-day-exs{display:flex;flex-direction:column;gap:4px;padding-left:8px}
.sp-day-ex{font-size:13px;color:var(--text2)}

.sp-summary{padding:16px 20px;background:#fafbfc;border:1px solid var(--border);border-radius:var(--radius);margin-bottom:20px}
.sp-summary-title{font-weight:600;font-size:14px;margin-bottom:6px}
.sp-summary-text{font-size:13px;color:var(--text2);line-height:1.6}

.ftr{max-width:1000px;margin:40px auto 0;padding:20px 24px 32px;text-align:center;border-top:1px solid var(--border)}
.ftr .pw{font-size:12px;color:var(--text3)}
.ftr .pw .he{color:#f87171}
.ftr .vn{font-size:11px;color:var(--text3);margin-top:2px}

@media(max-width:640px){
  .container{padding:16px}
  .header-inner{padding:0 16px}
  .src-card{padding:16px}
  .grid{grid-template-columns:1fr}
  .mascot-card{flex-direction:column;text-align:center;padding:20px}
  .side-l,.side-r,.dots,body::before,body::after{display:none}
}
</style>
</head>
<body>
<div class="side-l"><div class="side-c c1"></div><div class="side-c c2"></div><div class="side-c c3"></div></div>
<div class="side-r"><div class="side-c c1"></div><div class="side-c c2"></div><div class="side-c c3"></div></div>
<div class="dots dl"></div><div class="dots dr"></div>

<div class="app-wrap">
<div class="header">
<div class="header-inner">
<div class="h-left">
<div class="h-logo">S</div>
<h1>StudyPilot</h1>
<span class="badge">多源知识获取</span>
</div>
<div class="h-intro">上传文件 · 提取知识 · 综合融合</div>
</div>
</div>

<div class="container">
<!-- 吉祥物区 -->
<div class="mascot-wrap" style="padding:0">
<div class="mascot-card">
<div class="m-avatar" id="mAv">🎓</div>
<div class="m-text">
<div class="greeting">你好！我是你的学习伙伴 <span class="hl">StudyPilot</span> 🤗</div>
<div class="msg">上传你的课件或期末重点，我帮你提取知识体系。支持 PPTX / DOCX / PDF / MD / TXT，多个来源自动融合去重 ✨</div>
</div>
<div class="m-badge"><span class="m-dot"></span><span id="llmSt">已连接</span></div>
</div>
</div>

<div class="add-row">
<button class="add-btn" onclick="addSource('file')"><span class="icon">📄</span> 上传文件</button>
<button class="add-btn" onclick="addSource('text')"><span class="icon">✏️</span> 输入期末重点</button>
</div>

<div class="src-list" id="srcList">
<div class="emp" id="emp">
<div class="bi">📚</div>
<div class="ti">开始构建你的知识体系</div>
<div class="de">点击上方按钮，上传你的学习资料吧</div>
</div>
</div>

<div class="ms" id="ms"><div class="mbw"><button class="mb" id="mb" onclick="mergeAll()">🔗 综合融合所有来源</button></div></div>

<div class="mr" id="mr">
<div class="rh"><h2>🧠 综合知识体系</h2><span class="sb" id="mSubj"></span></div>
<div class="rs">融合自 <strong id="mSrcs"></strong> · <span id="mStats"></span></div>
<div class="graph-wrap">
<div class="ga" id="networkContainer"></div>
<div class="graph-legend">
<span class="lg-item"><span class="lg-dot" style="background:#4ade80"></span> Lv1 简单</span>
<span class="lg-item"><span class="lg-dot" style="background:#22d3ee"></span> Lv2 易懂</span>
<span class="lg-item"><span class="lg-dot" style="background:#60a5fa"></span> Lv3 应用</span>
<span class="lg-item"><span class="lg-dot" style="background:#f59e0b"></span> Lv4 综合</span>
<span class="lg-item"><span class="lg-dot" style="background:#ef4444"></span> Lv5 高阶</span>
<span class="lg-divider"></span>
<span class="lg-item"><span class="lg-line" style="border-color:#93c5fd"></span> 前置依赖</span>
<span class="lg-item"><span class="lg-line dashed" style="border-color:#a78bfa"></span> 组成关系</span>
</div>
</div>
<div class="dc-wrap" id="dcWrap" style="display:none">
  <div class="dc-header">
    <div class="dc-title">📊 难度分布 <span class="dc-badge" id="dcBadge">Lv1-5</span></div>
    <span class="dc-sub">难度等级分布 · 直观了解知识结构</span>
  </div>
  <div class="dc-body" id="dcBody"></div>
</div>
<div class="grid" id="mGrid"></div>
<div class="export-section" id="exportSection">
<div class="export-hint">📥 下载知识提纲 — 内容基于你的原始资料，由AI生成详细复习提纲</div>
<div class="export-actions">
<button class="btn-export btn-export-md" onclick="exportOutline('md')">📋 导出 Markdown</button>
<button class="btn-export btn-export-docx" onclick="exportOutline('docx')">📝 导出 Word 文档</button>
</div>
</div>
</div>
</div>

<!-- ===== 练习题区域 ===== -->
<div class="exercise-section" id="exerciseSection">
  <div class="ex-header">
    <div class="ex-title">📝 智能出题</div>
    <div class="ex-hint">基于知识体系生成练习题，巩固学习效果</div>
  </div>
  <div class="ex-types" id="exTypes">
    <label class="ex-type" onclick="toggleType(this,'choice')">
      <span class="et-icon">🔤</span>
      <span class="et-name">选择题</span>
      <span class="et-desc">概念辨析 · 4个选项</span>
    </label>
    <label class="ex-type" onclick="toggleType(this,'fill')">
      <span class="et-icon">✏️</span>
      <span class="et-name">填空题</span>
      <span class="et-desc">精确记忆 · 关键词</span>
    </label>
    <label class="ex-type" onclick="toggleType(this,'short')">
      <span class="et-icon">📄</span>
      <span class="et-name">简答题</span>
      <span class="et-desc">理解表达 · 简述</span>
    </label>
    <label class="ex-type" onclick="toggleType(this,'essay')">
      <span class="et-icon">📝</span>
      <span class="et-name">大题</span>
      <span class="et-desc">综合应用 · 多步骤</span>
    </label>
  </div>
  <div class="ex-diff-row">
    <span class="ex-count-label">难度偏好：</span>
    <div class="ex-diff-options">
      <span class="ex-diff-tag" data-diff="easy" onclick="selectDifficulty(this)">🌱 简单</span>
      <span class="ex-diff-tag" data-diff="medium" onclick="selectDifficulty(this)">🔥 中等</span>
      <span class="ex-diff-tag" data-diff="hard" onclick="selectDifficulty(this)">💪 困难</span>
      <span class="ex-diff-tag sel" data-diff="mixed" onclick="selectDifficulty(this)">🎲 混合</span>
    </div>
  </div>
  <div class="ex-count-row">
    <span class="ex-count-label">题目数量：</span>
    <input type="range" id="exCount" min="3" max="20" value="8" oninput="updateExCount(this.value)">
    <span class="ex-count-val" id="exCountVal">8 题</span>
  </div>
  <div class="ex-actions">
    <button class="btn-ex-generate" id="btnExGen" onclick="generateExercises()">🚀 开始生成练习题</button>
  </div>
</div>

<!-- 练习题结果 -->
<div class="ex-result" id="exResult">
  <div class="erh"><h2>📝 练习题</h2><span class="er-sub" id="erSubj"></span></div>
  <div class="er-info" id="erInfo"></div>
  <div class="er-list" id="erList"></div>
  <div class="export-section" id="exExportSection">
    <div class="export-hint">📥 下载练习题 — 包含题目、答案与解析</div>
    <div class="export-actions">
      <button class="btn-export btn-export-md" onclick="exportExercises('md')">📋 导出 Markdown</button>
      <button class="btn-export btn-export-docx" onclick="exportExercises('docx')">📝 导出 Word 文档</button>
    </div>
  </div>
</div>

<!-- ===== 复习计划 ===== -->
<div class="sp-section" id="spSection">
  <div class="sp-header">
    <div class="sp-title">📅 复习计划</div>
    <div class="sp-hint">输入考试日期，自动生成每日复习安排</div>
  </div>
  <div class="sp-row">
    <span style="font-size:14px;color:var(--text2);white-space:nowrap">📆 考试日期：</span>
    <input type="date" class="sp-date-input" id="examDate">
    <span style="font-size:14px;color:var(--text2);white-space:nowrap">复习深度：</span>
    <div class="sp-depth-options">
      <span class="sp-depth-tag" data-d="light" onclick="selectPlanDepth(this)">🌱 轻松</span>
      <span class="sp-depth-tag sel" data-d="normal" onclick="selectPlanDepth(this)">🔥 标准</span>
      <span class="sp-depth-tag" data-d="intensive" onclick="selectPlanDepth(this)">💪 强化</span>
    </div>
  </div>
  <div class="ex-actions">
    <button class="btn-ex-generate" id="btnPlan" onclick="generatePlan()">📅 生成复习计划</button>
  </div>
</div>

<!-- 复习计划结果 -->
<div class="sp-result" id="spResult">
  <div class="spr-header"><h2>📅 复习计划</h2><span class="spr-sub" id="sprSubj"></span></div>
  <div class="spr-info" id="sprInfo"></div>
  <div class="sp-day-list" id="spDayList"></div>
  <div class="sp-summary" id="spSummary" style="display:none">
    <div class="sp-summary-title">💡 复习建议</div>
    <div class="sp-summary-text" id="spSummaryText"></div>
  </div>
  <div class="export-section" id="spExportSection" style="display:none">
    <div class="export-hint">📥 下载复习计划 — 每日任务一目了然</div>
    <div class="export-actions">
      <button class="btn-export btn-export-md" onclick="exportPlan('md')">📋 导出 Markdown</button>
      <button class="btn-export btn-export-docx" onclick="exportPlan('docx')">📝 导出 Word 文档</button>
    </div>
  </div>
</div>

<div class="ftr">
<div class="pw">Made with <span class="he">♥</span> by StudyPilot · 你的智能学习伴侣</div>
<div class="vn">v0.1.0 · HarmonyOS Agent Innovation</div>
</div>
</div>

<script>
fetch('/health').then(r=>r.json()).then(d=>{
  document.getElementById('llmSt').textContent = d.llm==='connected'?'已连接':'离线模式';
}).catch(()=>document.getElementById('llmSt').textContent='未连接');

let sid=0; const srcs=new Map();
const FI={pptx:'📊',ppt:'📊',docx:'📝',doc:'📝',pdf:'📕',md:'📋',txt:'📄'};
const FL={pptx:'PPTX',ppt:'PPT',docx:'DOCX',doc:'DOC',pdf:'PDF',md:'MD',txt:'TXT'};
function gt(fn){const m={pptx:'pptx',ppt:'ppt',docx:'docx',doc:'doc',pdf:'pdf',md:'md',txt:'txt'};return m[fn.split('.').pop().toLowerCase()]||'?'}

function addSource(t){
  const id=++sid, c=document.createElement('div');
  c.className='src-card';c.id='s'+id;
  if(t==='file'){
    c.innerHTML=`<div class="head"><span class="ficon">📄</span><span class="nm"><span class="num">文件</span><span class="fn-text"></span><span class="sn">点击选择</span></span><span class="st pd">待上传</span><button class="del-btn" onclick="rm(${id})">✕</button></div>
    <div class="fdrop" id="dp${id}"><div class="di">📁</div><div class="dt">拖拽或点击 <strong>浏览文件</strong></div><div class="dh">PPTX · DOCX · PDF · MD · TXT</div><input type="file" accept=".pptx,.ppt,.docx,.doc,.pdf,.md,.txt" id="f${id}" onchange="hf(${id},this)"></div>
    <div class="finfo" id="fi${id}"><span class="fi" id="fii${id}">📄</span><span class="fn" id="fin${id}"></span><span class="ft" id="fit${id}"></span><span class="fs" id="fis${id}"></span></div>
    <div class="err" id="er${id}"></div>
    <div class="pv" id="pv${id}"><div class="stx" id="stx${id}"></div><div class="tags" id="tgs${id}"></div></div>`;
  } else {
    c.innerHTML=`<div class="head"><span class="ficon">✏️</span><span class="nm"><span class="num">期末重点</span><span class="sn">手动输入</span></span><span class="st pd">待提取</span><button class="del-btn" onclick="rm(${id})">✕</button></div>
    <div class="ta"><textarea id="tx${id}" placeholder="粘贴期末复习重点...&#10;支持多段文字、章节标题、关键概念"></textarea></div>
    <div class="acts"><button class="btn-p" onclick="et(${id})">🚀 提取知识点</button></div>
    <div class="err" id="er${id}"></div>
    <div class="pv" id="pv${id}"><div class="stx" id="stx${id}"></div><div class="tags" id="tgs${id}"></div></div>`;
  }
  const e=document.getElementById('emp');if(e)e.remove();
  document.getElementById('srcList').appendChild(c);
  const tcnt=Array.from(srcs.values()).filter(x=>x.type==='text').length+1;
  srcs.set(id,{type:t,data:null,status:'pending',name:t==='text'?'期末重点'+tcnt:null});
  renumber();umb();
}

function rm(id){
  document.getElementById('s'+id)?.remove();srcs.delete(id);
  renumber();
  if(!srcs.size)document.getElementById('srcList').innerHTML='<div class="emp" id="emp"><div class="bi">📚</div><div class="ti">开始构建你的知识体系</div><div class="de">点击上方按钮吧</div></div>';
  umb();
}

function hf(id,inp){
  const f=inp.files[0];if(!f)return;
  const ft=gt(f.name);if(ft==='?'){return se(id,'不支持格式')}
  const s=srcs.get(id);s.file=f;s.name=f.name;
  document.querySelector('#s'+id+' .fn-text').textContent=' '+f.name;
  document.querySelector('#s'+id+' .sn').textContent=FL[ft]||ft;
  document.querySelector('#s'+id+' .fdrop').style.display='none';
  const fi=document.getElementById('fi'+id);fi.classList.add('sh');
  document.getElementById('fii'+id).textContent=FI[ft]||'📄';
  document.getElementById('fin'+id).textContent=f.name;
  document.getElementById('fit'+id).textContent=FL[ft]||ft;
  document.getElementById('fis'+id).textContent=(f.size/1024/1024).toFixed(1)+' MB';
  document.getElementById('pv'+id).classList.remove('sh');
  document.getElementById('er'+id).classList.remove('sh');
  us(id,'pd','待上传');umb();ef(id);
}

async function ef(id){
  const s=srcs.get(id);if(!s||!s.file)return;
  us(id,'ld','解析中...');
  const fd=new FormData();fd.append('file',s.file);
  try{
    const r=await fetch('/api/upload',{method:'POST',body:fd}),d=await r.json();
    if(!r.ok)throw new Error(d.detail||'失败');
    window._lastMergeData = d;
    s.data=d;s.status='done';us(id,'dn','✅ 已提取');rp(id,d);umb();
  }catch(e){se(id,e.message);us(id,'er','❌ 失败')}
}

async function et(id){
  const ta=document.getElementById('tx'+id),txt=ta.value.trim();
  if(!txt){se(id,'请输入内容');return}
  const s=srcs.get(id);
  if(!s.name)s.name='期末重点'+(Array.from(srcs.keys()).indexOf(id)+1);
  us(id,'ld','提取中...');
  document.getElementById('er'+id).classList.remove('sh');document.getElementById('pv'+id).classList.remove('sh');
  try{
    const r=await fetch('/api/extract',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:txt,subject:s.name})}),d=await r.json();
    if(!r.ok)throw new Error(d.detail||'失败');
    s.data=d;s.status='done';us(id,'dn','✅ 已提取');rp(id,d);umb();
  }catch(e){se(id,e.message||e);us(id,'er','❌ 失败')}
}

function rp(id,d){
  document.getElementById('stx'+id).innerHTML='<strong>'+d.knowledge_points.length+'</strong> 个知识点 · <strong>'+d.relations.length+'</strong> 条关系';
  document.getElementById('tgs'+id).innerHTML=d.knowledge_points.map(k=>'<span class="tag">'+k.title+'<span class="df">Lv'+k.difficulty+'</span></span>').join('');
  document.getElementById('pv'+id).classList.add('sh');
}

function us(id,cls,lb){
  const e=document.querySelector('#s'+id+' .st');
  if(!e)return;e.className='st '+cls;
  e.innerHTML=cls==='ld'?'<span class="sp"></span>'+lb:lb;
}
function se(id,m){const e=document.getElementById('er'+id);if(e){e.textContent=m;e.classList.add('sh')}}

/* ===== 动态编号 ===== */
function renumber(){
  let fi=0,ti=0;
  for(const[id,s]of srcs){
    const nm=document.querySelector('#s'+id+' .num');
    if(!nm)continue;
    if(s.type==='file'){fi++;nm.textContent='文件'+fi}
    else{ti++;s.name='期末重点'+ti;nm.textContent='期末重点'+ti}
  }
}

function umb(){
  const ds=Array.from(srcs.values()).filter(s=>s.status==='done'),b=document.getElementById('mb');
  if(ds.length>=1){document.getElementById('ms').classList.add('sh');b.textContent='🔗 综合融合所有来源 ('+ds.length+')';b.disabled=false}
  else{document.getElementById('ms').classList.remove('sh')}
}

async function mergeAll(){
  const ds=Array.from(srcs.entries()).filter(([_,s])=>s.status==='done'&&s.data).map(([id,s])=>({source_type:s.type,source_name:s.name,subject:s.data.subject||'?',knowledge_points:s.data.knowledge_points,relations:s.data.relations}));
  if(!ds.length)return;
  const b=document.getElementById('mb');b.disabled=true;b.textContent='🔄 融合中...';
  try{
    const r=await fetch('/api/merge',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sources:ds})}),d=await r.json();
    if(!r.ok)throw new Error(d.detail||'服务异常');
    document.getElementById('mSubj').textContent=d.subject;
    document.getElementById('mSrcs').textContent=d.merged_from.join('、');
    document.getElementById('mStats').textContent=d.knowledge_points.length+' 个知识点 · '+d.relations.length+' 条关系';
    document.getElementById('mGrid').innerHTML=d.knowledge_points.map((kp,i)=>'<div class="kpc"><div class="ki">#'+(i+1)+'</div><div class="kt">'+kp.title+'</div><div class="kd">'+(kp.description||'')+'</div><span class="kl">难度 Lv'+kp.difficulty+'</span></div>').join('');
    renderGraph(d.knowledge_points, d.relations);
    renderDifficultyChart(d.knowledge_points);
    document.getElementById('mr').classList.add('sh');
    document.getElementById('exportSection').classList.add('sh');
    document.getElementById('exerciseSection').classList.add('sh');
    document.getElementById('spSection').classList.add('sh');
    document.getElementById('mr').scrollIntoView({behavior:'smooth'});
  }catch(e){alert('融合失败: '+(e.message||e));}finally{b.disabled=false;umb()}
}

/* ===== 难度分布图表 ===== */
function renderDifficultyChart(kps){
  const wrap=document.getElementById('dcWrap');
  if(!kps||!kps.length){wrap.style.display='none';return}
  const counts=[0,0,0,0,0];
  kps.forEach(kp=>{const d=kp.difficulty;if(d>=1&&d<=5)counts[d-1]++});
  const max=Math.max(...counts,1);
  const colors=['#4ade80','#22d3ee','#60a5fa','#f59e0b','#ef4444'];
  const labels=['简单','易懂','应用','综合','高阶'];
  const descs=['记忆性常识概念，直接背诵即可','理解性知识，需掌握内在逻辑','应用性技能，能解决标准问题','分析综合性，需融会贯通多个知识点','评价创造性，高阶思维与复杂推理'];
  const total=kps.length;
  document.getElementById('dcBadge').textContent=total+' 个知识点';
  document.getElementById('dcBody').innerHTML=counts.map((c,i)=>`
    <div class="dc-row">
      <span class="dc-lb">Lv${i+1} ${labels[i]}</span>
      <div class="dc-bar-wrap" title="${descs[i]}"><div class="dc-bar" style="width:${max>0?c/max*100:0}%;background:${colors[i]}"></div></div>
      <span class="dc-cn">${c}</span>
      <span class="dc-pct">${total>0?Math.round(c/total*100):0}%</span>
    </div>
  `).join('');
  wrap.style.display='block';
}

/* ===== 知识图谱渲染 ===== */
const DIFF_COLORS = {1:'#4ade80',2:'#22d3ee',3:'#60a5fa',4:'#f59e0b',5:'#ef4444'};
const REL_COLORS = {prerequisite:'#93c5fd',composition:'#a78bfa',error:'#fca5a5'};
const REL_DASH = {prerequisite:false,composition:true,error:false};

function renderGraph(kps, rels){
  const container = document.getElementById('networkContainer');
  if(!kps||!kps.length){container.innerHTML='<div style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--text3);gap:8px"><div style="font-size:40px;opacity:.4">📊</div><div>暂无数据</div></div>';return}

  // 节点 — 按难度着色 + 大小
  const nodes = new vis.DataSet(kps.map((kp,i)=>{
    const size = 20 + (5 - kp.difficulty) * 2;
    return {
      id: kp.id||('k'+(i+1)), label: kp.title,
      title: '<b>'+kp.title+'</b><br/>'+kp.description+'<br/><small>难度 Lv'+kp.difficulty+'</small>',
      color: {background:DIFF_COLORS[kp.difficulty]||'#60a5fa',border:'#fff',highlight:{background:'#007dff',border:'#fff'}},
      font: {color:'#1a1a2e',size:13,face:'PingFang SC'},
      size, borderWidth:2,
      shadow:{enabled:true,color:'rgba(0,0,0,0.08)',size:4},
    }
  }));

  // 边
  const edges = new vis.DataSet(rels.map(r=>({
    from: r.source, to: r.target,
    label: r.type==='prerequisite'?'前置':r.type==='composition'?'组成':'错误',
    color: {color:REL_COLORS[r.type]||'#c4b5fd',opacity:0.6},
    width: 1.5,
    dashes: REL_DASH[r.type]||false,
    arrows: {to:{enabled:true,scaleFactor:0.6}},
    font: {size:10,color:'#9ca3af',face:'PingFang SC'},
    smooth: {type:'curvedCW',roundness:0.15},
  })));

  const data = {nodes, edges};

  const options = {
    physics:{ solver:'forceAtlas2Based', forceAtlas2Based:{gravitationalConstant:-40,springLength:160,springConstant:0.01}, stabilization:{iterations:100} },
    layout:{improvedLayout:true},
    interaction:{hover:true,tooltipDelay:200,zoomView:true,dragView:true},
    edges:{smooth:true},
    nodes:{shape:'dot'},
    groups:{},
    autoResize:true,
  };

  new vis.Network(container, data, options);
}

/* ===== 练习题 ===== */
const EX_TYPE_MAP = {choice:'选择题',fill:'填空题',short:'简答题',essay:'大题'};
let _selectedTypes = new Set();
let _selectedDifficulty = 'mixed';
let _lastExerciseData = null;

function selectDifficulty(el){
  document.querySelectorAll('.ex-diff-tag').forEach(t=>t.classList.remove('sel'));
  el.classList.add('sel');
  _selectedDifficulty = el.dataset.diff;
}

function toggleType(el, type){
  el.classList.toggle('sel');
  if(el.classList.contains('sel')) _selectedTypes.add(type);
  else _selectedTypes.delete(type);
  document.getElementById('btnExGen').disabled = _selectedTypes.size===0;
}

function updateExCount(val){
  document.getElementById('exCountVal').textContent = val+' 题';
}

async function generateExercises(){
  if(_selectedTypes.size===0){alert('请至少选择一种题型');return}
  const d = window._lastMergeData;
  if(!d||!d.knowledge_points||!d.knowledge_points.length){alert('请先生成知识体系');return}

  showExerciseLoading();
  const btn = document.getElementById('btnExGen');
  btn.disabled = true;

  try{
    const r = await fetch('/api/exercise/generate',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({
        subject: d.subject,
        knowledge_points: d.knowledge_points,
        relations: d.relations,
        types: Array.from(_selectedTypes),
        difficulty: _selectedDifficulty,
        count: parseInt(document.getElementById('exCount').value),
      })
    });
    if(!r.ok){const e=await r.json();throw new Error(e.detail||'出题失败')}

    const data = await r.json();
    _lastExerciseData = data;
    renderExercises(data);
    document.getElementById('exResult').classList.add('sh');
    document.getElementById('exResult').scrollIntoView({behavior:'smooth'});
  }catch(e){
    alert('出题失败: '+(e.message||e));
  }finally{
    btn.disabled=false;
    hideExerciseLoading();
  }
}

function renderExercises(data){
  const list = document.getElementById('erList');
  document.getElementById('erSubj').textContent = data.subject;

  // 统计信息
  const stats = Object.entries(data.type_stats||{}).map(([k,v])=>k+' '+v+'道').join(' · ');
  document.getElementById('erInfo').textContent = '共 '+data.questions.length+' 题 · '+stats;

  list.innerHTML = data.questions.map((q,i)=>{
    const typeLabel = EX_TYPE_MAP[q.type]||q.type;
    const diffStars = '★'.repeat(q.difficulty)+'☆'.repeat(5-q.difficulty);
    let optionsHtml = '';
    if(q.options&&q.options.length){
      optionsHtml = '<div class="eq-options">'+q.options.map(o=>'<div class="eq-option">'+o+'</div>').join('')+'</div>';
    }
    return '<div class="eq-card">'
      +'<div class="eq-head"><span class="eq-num">'+(i+1)+'</span><span class="eq-type">'+typeLabel+'</span><span class="eq-diff">'+diffStars+'</span></div>'
      +'<div class="eq-question">'+q.question.replace(/\n/g,'<br>')+'</div>'
      +optionsHtml
      +'<button class="eq-toggle" onclick="toggleAnswer('+i+')">📖 查看答案与解析</button>'
      +'<div class="eq-answer" id="ans'+i+'"><div class="ea-label">✅ 参考答案</div><div class="ea-text">'+q.answer.replace(/\n/g,'<br>')+'</div>'
      +(q.explanation?'<div class="ea-exp">💡 解析：'+q.explanation.replace(/\n/g,'<br>')+'</div>':'')
      +'</div></div>';
  }).join('');

  document.getElementById('exExportSection').classList.add('sh');
}

function toggleAnswer(idx){
  const el = document.getElementById('ans'+idx);
  if(el) el.classList.toggle('sh');
}

/* ===== 练习题导出 ===== */
function exportExercises(fmt){
  const d = _lastExerciseData;
  if(!d||!d.questions||!d.questions.length){alert('没有练习题可导出');return}
  showExerciseLoading();

  fetch('/api/exercise/export/'+fmt,{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({
      subject: d.subject,
      questions: d.questions,
    })
  }).then(r=>{
    if(!r.ok)throw new Error('导出失败');
    return r.blob();
  }).then(blob=>{
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = d.subject+'-练习题.'+(fmt==='md'?'md':'docx');
    a.style.display='none';
    document.body.appendChild(a);
    a.click();
    setTimeout(()=>{document.body.removeChild(a);URL.revokeObjectURL(url)},2000);
  }).catch(e=>{alert('导出失败: '+(e.message||e))})
  .finally(()=>{hideExerciseLoading()});
}

/* ===== 练习题加载动画 ===== */
function showExerciseLoading(){
  const o = document.createElement('div');
  o.id = 'exLoadingOverlay';
  o.innerHTML = `
    <div class="lo-bg"></div>
    <div class="lo-box">
      <div class="lo-book">
        <div class="bk" style="background:linear-gradient(135deg,#f59e0b,#f97316)"></div>
        <div class="pg"></div>
        <div class="eye-l"></div><div class="eye-r"></div>
        <div class="mouth"></div>
        <div class="lo-sparkles"><span>✏️</span><span>📝</span><span>💡</span></div>
      </div>
      <div class="lo-text">📝 练习题生成ing<span class="lo-dots">...</span></div>
      <div class="lo-hint">小书本正在努力出题 <span class="lo-wave">📖</span></div>
    </div>`;
  document.body.appendChild(o);
  let i=0;
  o._dotInterval = setInterval(()=>{
    const d=o.querySelector('.lo-dots');
    if(d){i++;d.textContent='.'.repeat((i%3)+1)}
  },600);
}
function hideExerciseLoading(){
  const o=document.getElementById('exLoadingOverlay');
  if(o){clearInterval(o._dotInterval);o.remove()}
}

/* ===== 复习计划 ===== */
let _planDepth = 'normal';
let _lastPlanData = null;

function selectPlanDepth(el){
  document.querySelectorAll('.sp-depth-tag').forEach(t=>t.classList.remove('sel'));
  el.classList.add('sel');
  _planDepth = el.dataset.d;
}

async function generatePlan(){
  const d = window._lastMergeData;
  if(!d||!d.knowledge_points||!d.knowledge_points.length){alert('请先生成知识体系');return}
  const examDate = document.getElementById('examDate').value;
  if(!examDate){alert('请选择考试日期');return}

  showPlanLoading();
  const btn = document.getElementById('btnPlan');
  btn.disabled = true;

  try{
    // 如果有练习题数据，一起传过去
    const exData = _lastExerciseData;
    const body = {
      subject: d.subject,
      knowledge_points: d.knowledge_points,
      relations: d.relations,
      exam_date: examDate,
      depth: _planDepth,
    };
    if(exData && exData.questions && exData.questions.length){
      body.exercises = exData.questions;
    }

    const r = await fetch('/api/studyplan/generate',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body)
    });
    if(!r.ok){const e=await r.json();throw new Error(e.detail||'生成失败')}

    const data = await r.json();
    _lastPlanData = data;
    renderPlan(data);
    document.getElementById('spResult').classList.add('sh');
    document.getElementById('spResult').scrollIntoView({behavior:'smooth'});
  }catch(e){
    alert('生成复习计划失败: '+(e.message||e));
  }finally{
    btn.disabled=false;
    hidePlanLoading();
  }
}

function renderPlan(data){
  const list = document.getElementById('spDayList');
  document.getElementById('sprSubj').textContent = data.subject;
  document.getElementById('sprInfo').textContent = '距离考试 '+data.total_days+' 天 · 共 '+data.plan_days.length+' 天计划';

  list.innerHTML = data.plan_days.map((pd,i)=>{
    const kps = (pd.knowledge_points||[]).map(kp => '<span class="sp-day-kp">'+kp+'</span>').join('');
    const exs = (pd.exercises||[]).map(ex => '<div class="sp-day-ex">• '+ex+'</div>').join('');
    return '<div class="sp-day-card">'
      +'<div class="sp-day-head" onclick="togglePlanDay(this)">'
      +'<span class="sp-day-num">'+pd.day+'</span>'
      +'<span class="sp-day-date">'+pd.date+'</span>'
      +'<span class="sp-day-title">'+pd.title+'</span>'
      +'<span class="sp-day-dur">⏱ '+pd.duration+'</span>'
      +'<span class="sp-day-arrow">▼</span>'
      +'</div>'
      +'<div class="sp-day-body"><div class="sp-day-section-title">📖 复习知识点</div><div class="sp-day-kps">'+kps+'</div>'
      +(exs?'<div class="sp-day-section-title">✍️ 配套练习</div><div class="sp-day-exs">'+exs+'</div>':'')
      +'</div></div>';
  }).join('');

  if(data.summary){
    document.getElementById('spSummary').style.display='block';
    document.getElementById('spSummaryText').textContent = data.summary;
  }
  document.getElementById('spExportSection').style.display='block';
}

function togglePlanDay(head){
  head.classList.toggle('open');
  const body = head.nextElementSibling;
  if(body) body.classList.toggle('open');
}

/* ===== 复习计划导出 ===== */
async function exportPlan(fmt){
  const d = _lastPlanData;
  if(!d||!d.plan_days||!d.plan_days.length){alert('没有复习计划可导出');return}
  showPlanLoading();
  try{
    const r = await fetch('/api/studyplan/export/'+fmt,{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({
        subject: d.subject,
        exam_date: d.exam_date,
        plan_days: d.plan_days,
        summary: d.summary||'',
      })
    });
    if(!r.ok)throw new Error('导出失败');
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = d.subject+'-复习计划.'+(fmt==='md'?'md':'docx');
    a.style.display='none';
    document.body.appendChild(a);
    a.click();
    setTimeout(()=>{document.body.removeChild(a);URL.revokeObjectURL(url)},2000);
  }catch(e){alert('导出失败: '+(e.message||e))}
  finally{hidePlanLoading()}
}

function showPlanLoading(){
  const o = document.createElement('div');
  o.id = 'planLoadingOverlay';
  o.innerHTML = `
    <div class="lo-bg"></div>
    <div class="lo-box">
      <div class="lo-book">
        <div class="bk" style="background:linear-gradient(135deg,#8b5cf6,#6366f1)"></div>
        <div class="pg"></div>
        <div class="eye-l"></div><div class="eye-r"></div>
        <div class="mouth"></div>
        <div class="lo-sparkles"><span>📅</span><span>🗓️</span><span>⭐</span></div>
      </div>
      <div class="lo-text">📅 计划生成中<span class="lo-dots">...</span></div>
      <div class="lo-hint">小书本正在为你规划复习安排 <span class="lo-wave">📖</span></div>
    </div>`;
  document.body.appendChild(o);
  let i=0;
  o._dotInterval = setInterval(()=>{
    const d=o.querySelector('.lo-dots');
    if(d){i++;d.textContent='.'.repeat((i%3)+1)}
  },600);
}
function hidePlanLoading(){
  const o=document.getElementById('planLoadingOverlay');
  if(o){clearInterval(o._dotInterval);o.remove()}
}
</script>
</body>
</html>"""
