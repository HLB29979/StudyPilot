"""StudyPilot FastAPI 入口"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# 加载 .env 环境变量（优先加载，在其他模块导入前）
load_dotenv(Path(__file__).parent / ".env")

from api.course_answers import router as course_answers_router
from api.course_exercise import router as course_exercise_router
from api.courses import router as courses_router
from api.exercise import router as exercise_router
from api.export import router as export_router
from api.extract import router as extract_router
from api.llm_client import check_connection
from api.merge import router as merge_router
from api.plantasks import router as plantasks_router
from api.profile import router as profile_router
from api.studyplan import router as studyplan_router
from core.db import init_db
from upload import router as upload_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="StudyPilot API",
    description="智能学习伴侣后端服务",
    version="0.2.0",
    lifespan=lifespan,
)

# CORS — 允许鸿蒙客户端及本地调试跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(extract_router)
app.include_router(merge_router)
app.include_router(export_router)
app.include_router(exercise_router)
app.include_router(studyplan_router, prefix="/api/studyplan")
app.include_router(upload_router)

# 课程数据底座
app.include_router(courses_router)
app.include_router(course_answers_router)
app.include_router(profile_router)
app.include_router(plantasks_router)
app.include_router(course_exercise_router)


@app.get("/")
async def root():
    return {"service": "StudyPilot", "status": "running", "version": "0.2.0"}


@app.get("/health")
async def health():
    llm_ok = await check_connection()
    return {
        "status": "ok" if llm_ok else "degraded",
        "llm": "connected" if llm_ok else "disconnected",
    }
