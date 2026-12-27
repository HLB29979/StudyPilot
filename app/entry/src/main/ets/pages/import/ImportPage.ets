/**
 * 导入资料：选择/新建服务端课程 -> 上传课件 -> 同步知识点 -> 按画像生成练习。
 * 由 Index 以组件形式挂载，不再使用 router 传参。
 */
import { common } from '@kit.AbilityKit';
import { promptAction } from '@kit.ArkUI';
import { BusinessError } from '@kit.BasicServicesKit';
import { validDate } from '../../service/ExamPlan';
import { ApiClient, ApiError } from '../../service/ApiClient';
import { FileService, SUPPORTED_EXTENSIONS } from '../../service/FileService';
import {
  currentRemoteId,
  generateQuestions,
  setCurrentCourse,
  syncKnowledge
} from '../../service/RemoteSync';
import { getSubjectByRemoteId, upsertSubjectByRemote } from '../../database/AppDatabase';
import { formatBytes, shortTime, statusLabel } from '../../common/Format';
import { themeOf, ThemeColors } from '../../common/Theme';
import {
  Course,
  CourseCreate,
  Material,
  SelectedFile
} from '../../model/Knowledge';

@Component
export struct ImportPage {
  onNavigate: (index: number) => void = () => {
  };
  @StorageLink('darkMode') darkMode: boolean = false;
  @State courses: Course[] = [];
  @State selectedCourseId: string = '';
  @State showNewCourse: boolean = false;
  @State newTitle: string = '';
  @State examDate: string = '';
  @State creating: boolean = false;
  @State filePath: string = '';
  @State fileName: string = '';
  @State fileSize: number = 0;
  @State fileExt: string = '';
  @State demoMode: boolean = false;
  @State phase: string = 'idle'; // idle / picking / uploading / success / error
  @State progress: number = 0;
  @State errorText: string = '';
  @State createdCount: number = 0;
  @State mergedCount: number = 0;
  @State syncedKpCount: number = 0;
  @State warnings: string[] = [];
  @State materials: Material[] = [];
  @State materialsLoading: boolean = false;
  @State coursesLoading: boolean = false;
  @State generating: boolean = false;

  t(): ThemeColors {
    return themeOf(this.darkMode);
  }

  aboutToAppear(): void {
    this.loadCourses();
  }

  async loadCourses(): Promise<void> {
    this.coursesLoading = true;
    try {
      const list: Course[] = await ApiClient.listCourses();
      for (let i = 0; i < list.length; i++) {
        await upsertSubjectByRemote(list[i].id, list[i].title);
      }
      this.courses = list;
      let target: string = currentRemoteId();
      if (target.length === 0 && list.length > 0) {
        target = list[0].id;
      }
      const selected: Course | undefined = list.find((c: Course) => c.id === target);
      if (selected !== undefined) {
        await this.selectCourse(selected);
      } else {
        this.selectedCourseId = '';
        this.materials = [];
      }
    } catch (err) {
      this.errorText = (err as Error).message;
    } finally {
      this.coursesLoading = false;
    }
  }

  async selectCourse(course: Course): Promise<void> {
    const local = await getSubjectByRemoteId(course.id);
    if (local !== undefined) {
      setCurrentCourse(local.id, course.id, course.title);
    }
    this.selectedCourseId = course.id;
    this.phase = 'idle';
    this.loadMaterials();
  }

  async createCourse(): Promise<void> {
    const title: string = this.newTitle.trim();
    if (title.length === 0) {
      promptAction.showToast({ message: '请填写课程名称' });
      return;
    }
    this.creating = true;
    try {
      const exam = this.examDate.trim();
      if (exam && !validDate(exam)) {
        promptAction.showToast({ message: '考试日期请填写真实日期，如 2027-06-20' });
        return;
      }
      const payload: CourseCreate = { title: title, subject: '', exam_date: exam };
      const course: Course = await ApiClient.createCourse(payload);
      this.newTitle = '';
      this.examDate = '';
      this.showNewCourse = false;
      await this.loadCourses();
      await this.selectCourse(course);
      promptAction.showToast({ message: '课程已创建，可以导入资料了' });
    } catch (err) {
      const message: string = err instanceof ApiError ? err.message : (err as Error).message;
      promptAction.showToast({ message: message });
    } finally {
      this.creating = false;
    }
  }

  async loadMaterials(): Promise<void> {
    if (this.selectedCourseId.length === 0) {
      return;
    }
    this.materialsLoading = true;
    try {
      this.materials = await ApiClient.listMaterials(this.selectedCourseId);
    } catch (err) {
      // 资料列表失败不打断主流程
    } finally {
      this.materialsLoading = false;
    }
  }

  async pickFile(): Promise<void> {
    this.phase = 'picking';
    this.errorText = '';
    try {
      const context = getContext(this) as common.UIAbilityContext;
      const picked: SelectedFile | null = await FileService.pickDocument(context);
      if (picked === null) {
        this.phase = 'idle';
        return;
      }
      this.filePath = picked.path;
      this.fileName = picked.name;
      this.fileSize = picked.size;
      this.fileExt = picked.ext;
      this.phase = 'idle';
    } catch (err) {
      const e = err as BusinessError;
      if (FileService.isCancel(e)) {
        this.phase = 'idle';
        return;
      }
      this.phase = 'error';
      this.errorText = e.message ?? '选择文件失败';
    }
  }

  clearFile(): void {
    FileService.cleanup(this.filePath);
    this.filePath = '';
    this.fileName = '';
    this.fileSize = 0;
    this.fileExt = '';
    this.phase = 'idle';
    this.progress = 0;
  }

  async upload(): Promise<void> {
    if (this.selectedCourseId.length === 0) {
      this.phase = 'error';
      this.errorText = '请先选择或新建一门课程';
      return;
    }
    if (this.filePath.length === 0) {
      this.phase = 'error';
      this.errorText = '请先选择一份资料';
      return;
    }
    this.phase = 'uploading';
    this.progress = 20;
    this.errorText = '';

    const file: SelectedFile = {
      path: this.filePath,
      name: this.fileName,
      size: this.fileSize,
      ext: this.fileExt
    };

    try {
      this.progress = 50;
      const result = await ApiClient.uploadMaterial(this.selectedCourseId, file, this.demoMode);
      this.progress = 80;
      this.createdCount = result.created;
      this.mergedCount = result.merged;
      this.warnings = result.warnings.slice();
      if (result.truncated || result.chunks_processed < result.chunks_total) {
        this.warnings.unshift('已处理 ' + result.chunks_processed + '/' + result.chunks_total +
          ' 块，仍有内容未处理。请拆分剩余内容后继续导入。');
      }
      this.progress = 100;
      this.phase = 'success';
      FileService.cleanup(this.filePath);
      this.filePath = '';
      this.fileName = '';
      this.fileSize = 0;
      this.fileExt = '';

      // 把服务端新知识点写入端侧 RDB，后续知识点/图谱/出题都能离线复用
      const local = await getSubjectByRemoteId(this.selectedCourseId);
      if (local !== undefined) {
        this.syncedKpCount = await syncKnowledge(local.id);
      }
      this.loadMaterials();
      promptAction.showToast({ message: `导入完成：新增 ${result.created} 个知识点` });
    } catch (err) {
      this.phase = 'error';
      this.progress = 0;
      this.errorText = err instanceof ApiError ? err.message : (err as Error).message;
    }
  }

  async generate(): Promise<void> {
    if (this.generating) {
      return;
    }
    this.generating = true;
    try {
      const local = await getSubjectByRemoteId(this.selectedCourseId);
      if (local === undefined) {
        promptAction.showToast({ message: '请先选择课程' });
        return;
      }
      const saved: number = await generateQuestions(local.id, 10);
      promptAction.showToast({ message: `已按画像生成 ${saved} 道题，去练习吧` });
      this.onNavigate(4);
    } catch (err) {
      promptAction.showToast({ message: (err as Error).message });
    } finally {
      this.generating = false;
    }
  }

  @Builder
  CourseCard() {
    Column({ space: 10 }) {
      Row() {
        Text('当前课程')
          .fontSize(18)
          .fontWeight(FontWeight.Medium)
          .fontColor(this.t().text)
        Blank()
        if (this.coursesLoading) {
          LoadingProgress().width(18).height(18).color(this.t().primary)
        }
        Text('＋ 新建')
          .fontSize(13)
          .fontColor(this.t().primary)
          .padding({ left: 10, right: 10, top: 4, bottom: 4 })
          .backgroundColor(this.t().selectedBg)
          .borderRadius(10)
          .onClick(() => {
            this.showNewCourse = !this.showNewCourse;
          })
      }
      .width('100%')

      if (this.showNewCourse) {
        TextInput({ placeholder: '考试日期（选填）YYYY-MM-DD', text: this.examDate })
          .height(40).fontSize(14).onChange((v: string) => { this.examDate = v; })
        Row({ space: 8 }) {
          TextInput({ placeholder: '例如：数据结构期末冲刺', text: this.newTitle })
            .layoutWeight(1)
            .height(40)
            .fontSize(14)
            .onChange((value: string) => {
              this.newTitle = value;
            })
          Button(this.creating ? '创建中…' : '创建')
            .height(40)
            .backgroundColor(this.t().primary)
            .fontColor('#FFFFFF')
            .enabled(!this.creating)
            .onClick(() => {
              this.createCourse();
            })
        }
        .width('100%')
      }

      if (this.courses.length === 0 && !this.coursesLoading) {
        Text('还没有服务端课程。点右上角「新建」创建一门，或检查后端是否已启动。')
          .fontSize(12)
          .fontColor(this.t().muted)
          .width('100%')
        if (this.errorText.length > 0) {
          Text('服务连接失败：' + this.errorText)
            .fontSize(11)
            .fontColor(this.t().bad)
            .width('100%')
        }
        Button('重试连接')
          .height(34)
          .fontSize(12)
          .backgroundColor(this.t().chipBg)
          .fontColor(this.t().text)
          .margin({ top: 4 })
          .onClick(() => {
            this.errorText = '';
            this.loadCourses();
          })
      } else {
        Scroll() {
          Row({ space: 8 }) {
            ForEach(this.courses, (course: Course) => {
              Text(course.title)
                .fontSize(13)
                .fontColor(this.selectedCourseId === course.id ? '#FFFFFF' : this.t().subText)
                .padding({ left: 14, right: 14, top: 8, bottom: 8 })
                .backgroundColor(this.selectedCourseId === course.id ? this.t().primary : this.t().chipBg)
                .borderRadius(16)
                .maxLines(1)
                .onClick(() => {
                  this.selectCourse(course);
                })
            }, (course: Course) => course.id)
          }
          .width('100%')
          .padding({ right: 4 })
          .justifyContent(FlexAlign.Start)
        }
        .scrollable(ScrollDirection.Horizontal)
        .scrollBar(BarState.Off)
        .width('100%')
      }
    }
    .width('100%')
    .padding(16)
    .backgroundColor(this.t().card)
    .borderRadius(12)
    .alignItems(HorizontalAlign.Start)
  }

  @Builder
  UploadCard() {
    Column({ space: 12 }) {
      Text('导入课件/笔记')
        .fontSize(18)
        .fontWeight(FontWeight.Medium)
        .fontColor(this.t().text)
      Text(`支持 ${SUPPORTED_EXTENSIONS.join(' / ')}，单文件不超过 20MB。上传后由大模型提取知识点并融合进课程。`)
        .fontSize(12)
        .fontColor(this.t().muted)
        .width('100%')

      if (this.filePath.length > 0) {
        Column({ space: 4 }) {
          Row() {
            Text(this.fileName)
              .fontSize(14)
              .fontColor(this.t().text)
              .maxLines(1)
              .textOverflow({ overflow: TextOverflow.Ellipsis })
              .layoutWeight(1)
            Text(formatBytes(this.fileSize))
              .fontSize(12)
              .fontColor(this.t().muted)
          }
          .width('100%')
          Text(`已复制到应用缓存 · ${this.fileExt}`)
            .fontSize(11)
            .fontColor(this.t().muted)
        }
        .width('100%')
        .padding(10)
        .backgroundColor(this.t().panel)
        .borderRadius(8)
        .alignItems(HorizontalAlign.Start)
      }

      Row() {
        Column({ space: 2 }) {
          Text('演示模式')
            .fontSize(14)
            .fontColor(this.t().text)
          Text('不调用大模型，用演示知识点快速跑通流程')
            .fontSize(11)
            .fontColor(this.t().muted)
        }
        .alignItems(HorizontalAlign.Start)
        .layoutWeight(1)
        Toggle({ type: ToggleType.Switch, isOn: this.demoMode })
          .selectedColor(this.t().primary)
          .onChange((isOn: boolean) => {
            this.demoMode = isOn;
          })
      }
      .width('100%')

      if (this.phase === 'uploading') {
        Column({ space: 6 }) {
          Progress({ value: this.progress, total: 100, type: ProgressType.Linear })
            .width('100%')
            .height(8)
            .color(this.t().primary)
          Text(this.demoMode ? '正在生成演示知识点…' : '正在解析并调用模型提取知识点…')
            .fontSize(12)
            .fontColor(this.t().muted)
        }
        .width('100%')
      } else if (this.phase === 'success') {
        Column({ space: 8 }) {
          Text('导入完成')
            .fontSize(16)
            .fontWeight(FontWeight.Medium)
            .fontColor(this.t().ok)
          Text(`新增 ${this.createdCount} · 合并 ${this.mergedCount} · 端侧已同步 ${this.syncedKpCount} 个知识点`)
            .fontSize(13)
            .fontColor(this.t().text)
            .width('100%')
          ForEach(this.warnings, (warning: string, index: number) => {
            Text(`⚠ ${warning}`)
              .fontSize(11)
              .fontColor(this.t().warn)
              .width('100%')
          }, (warning: string, index: number) => `${index}_${warning}`)

          Row({ space: 8 }) {
            Button('查看知识点')
              .layoutWeight(1)
              .height(40)
              .backgroundColor(this.t().primary)
              .fontColor('#FFFFFF')
              .onClick(() => this.onNavigate(2))
            Button(this.generating ? '生成中…' : '按画像出 10 题')
              .layoutWeight(1)
              .height(40)
              .backgroundColor(this.t().okBg)
              .fontColor(this.t().okText)
              .enabled(!this.generating)
              .onClick(() => {
                this.generate();
              })
          }
          .width('100%')
          Button('再导入一份')
            .width('100%')
            .height(40)
            .backgroundColor(this.t().chipBg)
            .fontColor(this.t().text)
            .onClick(() => {
              this.phase = 'idle';
              this.progress = 0;
            })
        }
        .width('100%')
        .alignItems(HorizontalAlign.Start)
      } else {
        if (this.phase === 'error' && this.errorText.length > 0) {
          Column({ space: 4 }) {
            Text('导入失败')
              .fontSize(13)
              .fontWeight(FontWeight.Medium)
              .fontColor(this.t().bad)
            Text(this.errorText)
              .fontSize(12)
              .fontColor(this.t().muted)
              .maxLines(4)
          }
          .width('100%')
          .padding(10)
          .backgroundColor(this.t().dangerBg)
          .borderRadius(8)
          .alignItems(HorizontalAlign.Start)
        }

        Row({ space: 8 }) {
          if (this.filePath.length === 0) {
            Button(this.phase === 'picking' ? '选择中…' : '选择资料')
              .layoutWeight(1)
              .height(44)
              .backgroundColor(this.t().primary)
              .fontColor('#FFFFFF')
              .enabled(this.phase !== 'picking')
              .onClick(() => this.pickFile())
          } else {
            Button('开始导入')
              .layoutWeight(1)
              .height(44)
              .backgroundColor(this.t().primary)
              .fontColor('#FFFFFF')
              .onClick(() => this.upload())
            Button('重新选择')
              .height(44)
              .backgroundColor(this.t().chipBg)
              .fontColor(this.t().text)
              .onClick(() => this.pickFile())
            Button('移除')
              .height(44)
              .backgroundColor(this.t().card)
              .fontColor(this.t().bad)
              .onClick(() => this.clearFile())
          }
        }
        .width('100%')
      }
    }
    .width('100%')
    .padding(16)
    .backgroundColor(this.t().card)
    .borderRadius(12)
    .alignItems(HorizontalAlign.Start)
  }

  @Builder
  MaterialsCard() {
    Column({ space: 8 }) {
      Row() {
        Text('已导入资料')
          .fontSize(18)
          .fontWeight(FontWeight.Medium)
          .fontColor(this.t().text)
        Blank()
        if (this.materialsLoading) {
          LoadingProgress().width(18).height(18).color(this.t().primary)
        }
      }
      .width('100%')

      if (this.materials.length === 0) {
        Text('这门课还没有导入记录。选择一份课件或笔记开始吧。')
          .fontSize(12)
          .fontColor(this.t().muted)
          .width('100%')
      } else {
        ForEach(this.materials, (material: Material) => {
          Column({ space: 3 }) {
            Row() {
              Text(material.filename)
                .fontSize(14)
                .fontColor(this.t().text)
                .maxLines(1)
                .textOverflow({ overflow: TextOverflow.Ellipsis })
                .layoutWeight(1)
              Text(statusLabel(material.status))
                .fontSize(11)
                .fontColor(material.status === 'failed' ? this.t().bad : this.t().ok)
            }
            .width('100%')
            Text(`${material.segment_count} 个来源段落 · ${material.char_count} 字 · ${shortTime(material.created_at)}`)
              .fontSize(11)
              .fontColor(this.t().muted)
          }
          .width('100%')
          .padding(10)
          .backgroundColor(this.t().panel)
          .borderRadius(8)
          .alignItems(HorizontalAlign.Start)
        }, (material: Material) => material.id)
      }
    }
    .width('100%')
    .padding(16)
    .backgroundColor(this.t().card)
    .borderRadius(12)
    .alignItems(HorizontalAlign.Start)
  }

  build() {
    List() {
      ListItem() {
        Column({ space: 14 }) {
          this.CourseCard()
          this.UploadCard()
          this.MaterialsCard()
        }
        .width('100%')
        .padding({ left: 16, right: 16, top: 16, bottom: 24 })
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.t().bg)
    .scrollBar(BarState.Off)
  }
}
