import { promptAction } from '@kit.ArkUI';
import { themeOf, ThemeColors } from '../../common/Theme';
import { dateFull } from '../../common/Utils';
import { Course } from '../../model/Knowledge';
import { PlanTaskInput } from '../../model/Remote';
import { ApiClient } from '../../service/ApiClient';
import { propose } from '../../service/ExamPlan';
import { retryAnswers } from '../../service/PracticeHistory';
import { syncKnowledge, syncPlan } from '../../service/RemoteSync';

@Component
export struct ExamPanel {
  @StorageLink('darkMode') dark: boolean = false;
  @StorageLink('currentCourseRemoteId') @Watch('reset') course: string = '';
  @StorageLink('currentCourseLocalId') local: number = 0;
  @StorageLink('currentCourseTitle') title: string = '';
  @State open: boolean = false;
  @State exam: string = '';
  @State busy: boolean = false;
  @State tasks: PlanTaskInput[] = [];
  @State hint: string = '';
  onSaved: (day: number) => void = () => {};

  t(): ThemeColors {
    return themeOf(this.dark);
  }

  reset(): void {
    this.open = false;
    this.tasks = [];
    this.exam = '';
    this.hint = '';
  }

  async toggle(): Promise<void> {
    if (this.busy) return;
    this.open = !this.open;
    if (!this.open || !this.course || this.exam) return;
    const course = this.course;
    try {
      const match = (await ApiClient.listCourses()).find((item: Course) => item.id === course);
      if (match && course === this.course && !this.exam) {
        this.exam = match.exam_date;
        if (this.exam && this.exam <= dateFull(Date.now()).slice(0, 10)) {
          this.hint = '已保存的考试日期已到，请填写新的考试日期。';
        }
      }
    } catch (_) {
      this.hint = '请检查服务端连接后再生成计划。';
    }
  }

  async preview(): Promise<void> {
    if (!this.course || this.busy) return;
    if (!this.exam || this.exam <= dateFull(Date.now()).slice(0, 10)) {
      this.hint = '请填写今天之后的考试日期，格式为 YYYY-MM-DD。';
      return;
    }
    this.busy = true;
    this.tasks = [];
    this.hint = '';
    const course = this.course;
    try {
      if (await retryAnswers() !== 0) this.hint = '有作答未同步，本次使用已有画像。';
      const profile = await ApiClient.getProfile(course);
      const old = await ApiClient.listPlanTasks(course);
      if (course !== this.course) return;
      const result = propose(course, this.exam, profile.points, old, Date.now());
      this.tasks = result.tasks;
      this.hint += '将安排 ' + this.tasks.length + ' 项，保留 ' + result.kept + ' 项人工调整或已处理的任务。';
      if (this.tasks.length && profile.summary.insufficient > 0) {
        this.hint += '\n“待评估”表示该知识点的有效作答还不到 2 次。';
      }
    } catch (err) {
      this.hint = (err as Error).message || '无法生成计划，请检查网络。';
    } finally {
      this.busy = false;
    }
  }

  async save(): Promise<void> {
    if (!this.tasks.length || this.busy) return;
    const course = this.course;
    const local = this.local;
    const first = this.tasks[0].due_at ?? 0;
    if (first <= Date.now()) {
      this.tasks = [];
      this.hint = '首项时间已过，请重新预览。';
      return;
    }
    this.busy = true;
    let sent = false;
    try {
      await syncKnowledge(local);
      if (course !== this.course) return;
      const result = await ApiClient.createPlanTasks(course, this.tasks, false, this.exam);
      sent = true;
      await syncPlan(local);
      if (course !== this.course) return;
      this.tasks = [];
      this.open = false;
      this.onSaved(first);
      promptAction.showToast({ message: '已写入日历 ' + (result.created + result.updated) + ' 项' });
    } catch (_) {
      this.hint = sent ? '已保存到服务端，请点击同步服务端更新日历。' : '未能保存，请检查网络和服务端版本后重试。';
    } finally {
      this.busy = false;
    }
  }

  build() {
    Column({ space: 10 }) {
      Row() {
        Text('考前复习计划').fontSize(15).fontWeight(FontWeight.Bold).fontColor(this.t().text)
        Blank()
        Button(this.open ? '收起' : '按考试日期安排').height(32).fontSize(13)
          .backgroundColor(this.t().selectedBg).fontColor(this.t().primary)
          .enabled(!this.busy).onClick(() => { this.toggle(); })
      }.width('100%')
      if (this.open) {
        if (this.course) {
          Text(this.title + ' · 未掌握、模糊的知识点优先，同档先复习错得多的内容。')
            .fontSize(13).lineHeight(19).fontColor(this.t().subText).width('100%')
          Row({ space: 8 }) {
            TextInput({ text: this.exam, placeholder: '考试日期 YYYY-MM-DD' })
              .layoutWeight(1).height(40).fontSize(14).enabled(!this.busy)
              .onChange((v: string) => { this.exam = v.trim(); this.tasks = []; this.hint = ''; })
            Button(this.busy ? '处理中' : '预览').height(36).fontSize(13).enabled(!this.busy)
              .backgroundColor(this.t().primary).onClick(() => { this.preview(); })
          }
          if (this.hint) {
            Text(this.hint).width('100%').fontSize(12).fontColor(this.t().subText)
          }
          if (this.tasks.length) {
            List({ space: 6 }) {
              ForEach(this.tasks, (task: PlanTaskInput) => {
                ListItem() {
                  Text(dateFull(task.due_at ?? 0) + '  ' + task.title).fontSize(13)
                    .lineHeight(20).fontColor(this.t().text).width('100%')
                }
              }, (task: PlanTaskInput) => task.id ?? task.title)
            }.height(Math.min(188, this.tasks.length * 48)).width('100%')
            Button('确认写入复习日历').height(38).fontSize(14).width('100%')
              .backgroundColor(this.t().primary).enabled(!this.busy).onClick(() => { this.save(); })
          }
        } else {
          Text('请先在导入页选择有知识点的在线课程。').fontSize(13).fontColor(this.t().subText)
        }
      }
    }.width('100%').padding(12).backgroundColor(this.t().card).borderRadius(14).margin({ bottom: 10 })
  }
}
