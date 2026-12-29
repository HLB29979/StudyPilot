/**
 * 学习画像：展示服务端按作答记录计算的掌握度、薄弱点与判断依据。
 * 这是报告 1 中的创新点「学习者画像驱动的自适应出题」的可见入口。
 */
import { promptAction } from '@kit.ArkUI';
import { getMeta, setMeta } from '../../database/AppDatabase';
import { masteryLabel } from '../../common/Utils';
import { retryAnswers } from '../../service/PracticeHistory';
import { ApiClient } from '../../service/ApiClient';
import { generateQuestions } from '../../service/RemoteSync';
import { themeOf, ThemeColors } from '../../common/Theme';
import { MasteryPoint, ProfileResponse, ProfileSummary, WeakPoint } from '../../model/Remote';

const EMPTY_SUMMARY: ProfileSummary = {
  total: 0,
  mastered: 0,
  fuzzy: 0,
  unmastered: 0,
  insufficient: 0,
  answered_points: 0
};

@Component
export struct ProfilePage {
  onNavigate: (index: number) => void = () => {
  };
  @StorageLink('darkMode') darkMode: boolean = false;
  @StorageLink('currentCourseRemoteId') @Watch('onCourseChanged') remoteCourseId: string = '';
  @StorageLink('currentCourseTitle') courseTitle: string = '';
  @StorageLink('currentCourseLocalId') localCourseId: number = 0;
  @State summary: ProfileSummary = EMPTY_SUMMARY;
  @State points: MasteryPoint[] = [];
  @State weakPoints: WeakPoint[] = [];
  @State loading: boolean = false;
  @State errorText: string = '';
  @State generating: boolean = false;
  @State loaded: boolean = false;
  @State snapshotTime: string = '';

  // 画像分三部分展示。summary 是全课概况，points 是逐个知识点的判断依据，
  // weak_points 只列出“未掌握”和“模糊”的知识点。更新这些 @State 后，界面会随之刷新。
  applyProfile(profile: ProfileResponse): void {
    this.summary = profile.summary;
    this.points = profile.points;
    this.weakPoints = profile.weak_points;
    this.loaded = true;
  }
  @State editing: string = '';
  @State changing: boolean = false;
  @StorageLink('pendingPapers') pendingPapers: number = 0;

  async setLevel(kp: string, level: string): Promise<void> {
    // 用户可以修正某个知识点的掌握度。传入空字符串表示撤销修正，原始作答记录仍然保留。
    // 修改后重新读取整份画像，让顶部统计、薄弱点清单和单项状态保持一致。
    if (this.changing || this.generating) return;
    this.changing = true;
    try {
      await ApiClient.changeLevel(this.remoteCourseId, kp, level);
      this.editing = '';
      await this.load();
      promptAction.showToast({ message: level ? '已更新掌握度' : '已恢复自动判断，保留全部作答' });
    } catch (_) {
      promptAction.showToast({ message: '修改失败，请确认课程和服务端连接' });
    } finally {
      this.changing = false;
    }
  }

  recentText(point: MasteryPoint): string {
    // 页面按从新到旧的顺序展示最近的作答，方便用户核对系统给出这个等级的原因。
    if (!point.recent || !point.recent.length) return '尚无作答，可先设置掌握度';
    const labels: string[] = [];
    for (const item of point.recent) labels.push(item.result === 'correct' ? '对' : '错');
    return '最近作答 ' + new Date(point.recent[0].answered_at).toLocaleString() + ' · 从新到旧 ' + labels.join(' / ');
  }

  t(): ThemeColors {
    return themeOf(this.darkMode);
  }

  // 首次进入页面和切换课程都会触发 load，确保展示的是当前课程的画像。
  aboutToAppear(): void {
    this.load();
  }

  onCourseChanged(): void {
    this.editing = '';
    this.load();
  }

  async load(): Promise<void> {
    // ① 确认当前课程。没有服务端课程 ID 时，清空上一门课的画像，避免混淆。
    if (this.remoteCourseId.length === 0) {
      this.points = [];
      this.weakPoints = [];
      this.summary = EMPTY_SUMMARY;
      this.loaded = false;
      return;
    }
    this.loading = true;
    this.errorText = '';
    this.snapshotTime = '';
    // ② 记下发起请求时的课程 ID。缓存也按课程分开存放，例如数学和英语各有一份。
    const course = this.remoteCourseId;
    const key = 'profile:' + course;
    try {
      // ③ 先尝试补传之前断网时保存的作答，再向服务端请求画像。
      // 若仍有作答没传成功，页面会提示画像可能不完整，用户可以点击重试。
      await retryAnswers();
      const profile = await ApiClient.getProfile(course);

      // ④ 处理切课时的网络延迟。比如用户已经从数学切到英语，迟到的数学结果就不能覆盖英语页面。
      if (this.remoteCourseId !== course) return;

      // ⑤ 服务端根据每个知识点的作答记录判定掌握度，客户端负责展示结果并保存一份本地副本。
      // 即使缓存写入失败，本次已经获取的画像仍然可以正常显示。
      this.applyProfile(profile);
      await setMeta(key, JSON.stringify(profile)).catch(() => console.warn('Profile cache unavailable'));
    } catch (err) {
      // ⑥ 联网读取失败时，尝试显示这门课上次保存的画像，并注明生成时间。
      // 如果从未成功缓存过，就提示用户联网重试。
      try {
        const raw = await getMeta(key);
        if (course !== this.remoteCourseId) return;
        if (raw) {
          const copy = JSON.parse(raw) as ProfileResponse;
          this.applyProfile(copy);
          this.snapshotTime = new Date(copy.generated_at).toLocaleString();
        } else this.errorText = (err as Error).message || '无法读取学习画像';
      } catch (_) {
        this.errorText = '当前没有可用的学习画像，请联网重试。';
      }
    } finally {
      if (course === this.remoteCourseId) this.loading = false;
    }
  }

  async generate(): Promise<void> {
    // 画像还用来指导下一次练习。客户端请求 10 道题，服务端按掌握度分配题量，优先照顾薄弱点。
    // 题目经过校验后可能少于 10 道，因此提示实际保存的数量，再跳转到练习页（索引 4）。
    if (this.generating || this.changing || this.localCourseId === 0) {
      return;
    }
    this.generating = true;
    try {
      const saved: number = await generateQuestions(this.localCourseId, 10);
      promptAction.showToast({ message: `已按画像生成 ${saved} 道题` });
      this.onNavigate(4);
    } catch (err) {
      promptAction.showToast({ message: (err as Error).message });
    } finally {
      this.generating = false;
    }
  }

  levelColor(level: string): string {
    const t: ThemeColors = this.t();
    if (level === 'mastered') {
      return t.ok;
    }
    if (level === 'fuzzy') {
      return t.warn;
    }
    if (level === 'unmastered') {
      return t.bad;
    }
    return t.muted;
  }

  levelBg(level: string): string {
    const t: ThemeColors = this.t();
    if (level === 'mastered') {
      return t.okBg;
    }
    if (level === 'unmastered') {
      return t.dangerBg;
    }
    if (level === 'fuzzy') {
      return t.chipBg;
    }
    return t.chipBg;
  }

  @Builder
  SummaryCard() {
    Column({ space: 12 }) {
      Row() {
        Column({ space: 2 }) {
          Text('学习者画像')
            .fontSize(18)
            .fontWeight(FontWeight.Medium)
            .fontColor(this.t().text)
          Text(this.courseTitle.length > 0 ? this.courseTitle : '当前课程')
            .fontSize(12)
            .fontColor(this.t().muted)
        }
        .alignItems(HorizontalAlign.Start)
        .layoutWeight(1)
        Button(this.generating ? '生成中…' : '按画像出题')
          .height(36)
          .fontSize(13)
          .backgroundColor(this.t().primary)
          .fontColor('#FFFFFF')
          .enabled(!this.generating && !this.changing)
          .onClick(() => {
            this.generate();
          })
      }
      .width('100%')

      Row({ space: 8 }) {
        this.Metric('知识点', this.summary.total, this.t().text)
        this.Metric('已掌握', this.summary.mastered, this.t().ok)
        this.Metric('模糊', this.summary.fuzzy, this.t().warn)
        this.Metric('未掌握', this.summary.unmastered, this.t().bad)
      }
      .width('100%')

      Column({ space: 4 }) {
        Text(`已作答知识点 ${this.summary.answered_points} / ${this.summary.total} · 待评估 ${this.summary.insufficient}`)
          .fontSize(11)
          .fontColor(this.t().muted)
          .width('100%')
        Text('每个知识点累计 2 次有效作答后，系统会自动评估掌握度。')
          .fontSize(11)
          .fontColor(this.t().subText)
          .width('100%')
        Text('最近连续答对 2 次为掌握，最近答错且累计错 2 次及以上为未掌握，其余为模糊。')
          .fontSize(10)
          .fontColor(this.t().muted)
          .width('100%')
      }
      .width('100%')
      .alignItems(HorizontalAlign.Start)
    }
    .width('100%')
    .padding(16)
    .backgroundColor(this.t().card)
    .borderRadius(12)
    .alignItems(HorizontalAlign.Start)
  }

  @Builder
  Metric(label: string, value: number, color: string) {
    Column({ space: 2 }) {
      Text(`${value}`)
        .fontSize(22)
        .fontWeight(FontWeight.Bold)
        .fontColor(color)
      Text(label)
        .fontSize(11)
        .fontColor(this.t().muted)
    }
    .layoutWeight(1)
    .alignItems(HorizontalAlign.Center)
  }

  @Builder
  EmptyState() {
    Column({ space: 10 }) {
      Text('还没有可分析的画像')
        .fontSize(16)
        .fontWeight(FontWeight.Medium)
        .fontColor(this.t().text)
      Text('画像来自作答记录。先导入资料、生成练习并完成一次自测，这里就会显示每个知识点的掌握度与判断依据。')
        .fontSize(12)
        .fontColor(this.t().muted)
        .textAlign(TextAlign.Center)
      Row({ space: 8 }) {
        Button('去导入资料')
          .height(40)
          .backgroundColor(this.t().chipBg)
          .fontColor(this.t().text)
          .onClick(() => this.onNavigate(1))
        Button('去练习')
          .height(40)
          .backgroundColor(this.t().primary)
          .fontColor('#FFFFFF')
          .onClick(() => this.onNavigate(4))
      }
    }
    .width('100%')
    .padding(24)
    .alignItems(HorizontalAlign.Center)
  }

  @Builder
  WeakCard() {
    Column({ space: 8 }) {
      Text('薄弱点 TOP')
        .fontSize(15)
        .fontWeight(FontWeight.Medium)
        .fontColor(this.t().text)
        .width('100%')
      if (this.weakPoints.length === 0) {
        Text(this.summary.insufficient > 0 ? '暂无已识别的薄弱点，可以先练习待评估的知识点。' : '目前没有薄弱点。')
          .fontSize(12)
          .fontColor(this.t().muted)
          .width('100%')
      } else {
        ForEach(this.weakPoints, (weak: WeakPoint) => {
          Row() {
            Text(weak.title)
              .fontSize(13)
              .fontColor(this.t().text)
              .layoutWeight(1)
              .maxLines(1)
              .textOverflow({ overflow: TextOverflow.Ellipsis })
            Text(weak.label)
              .fontSize(11)
              .fontColor(this.levelColor(weak.level))
              .padding({ left: 8, right: 8, top: 3, bottom: 3 })
              .backgroundColor(this.levelBg(weak.level))
              .borderRadius(8)
          }
          .width('100%')
          .padding({ top: 4, bottom: 4 })
        }, (weak: WeakPoint) => weak.kp_id)
      }
    }
    .width('100%')
    .padding(14)
    .backgroundColor(this.t().card)
    .borderRadius(12)
    .alignItems(HorizontalAlign.Start)
  }

  @Builder
  LevelButton(point: MasteryPoint, level: string, name: string) {
    Button(name).height(30).fontSize(12).layoutWeight(1)
      .fontColor(this.levelColor(level)).backgroundColor(this.levelBg(level))
      .enabled(!this.changing && !this.generating)
      .onClick(() => { this.setLevel(point.kp_id, level); })
  }

  @Builder
  PointRow(point: MasteryPoint) {
    Column({ space: 5 }) {
      Row() {
        Text(point.title)
          .fontSize(14)
          .fontWeight(FontWeight.Medium)
          .fontColor(this.t().text)
          .layoutWeight(1)
          .maxLines(1)
          .textOverflow({ overflow: TextOverflow.Ellipsis })
        Text(masteryLabel(point.level, point.label))
          .fontSize(11)
          .fontColor(this.levelColor(point.level))
          .padding({ left: 8, right: 8, top: 3, bottom: 3 })
          .backgroundColor(this.levelBg(point.level))
          .borderRadius(8)
      }
      .width('100%')
      Text(`作答 ${point.answer_count} · 正确 ${point.correct_count} · 错误 ${point.error_count} · 连续答对 ${point.consecutive_correct}`)
        .fontSize(11)
        .fontColor(this.t().subText)
        .width('100%')
      Text(this.recentText(point)).fontSize(11).fontColor(this.t().subText).width('100%')
      Row({ space: 8 }) {
        Button(this.editing === point.kp_id ? '收起' : '设置掌握度').height(30).fontSize(12)
          .backgroundColor(this.t().chipBg).fontColor(this.t().primary)
          .onClick(() => { this.editing = this.editing === point.kp_id ? '' : point.kp_id; })
        if (point.source === 'manual') {
          Button('恢复自动判断').height(30).fontSize(12).fontColor(this.t().primary)
            .backgroundColor(this.t().chipBg).enabled(!this.changing)
            .onClick(() => { this.setLevel(point.kp_id, ''); })
        }
      }
      if (this.editing === point.kp_id) {
        Row({ space: 4 }) {
          this.LevelButton(point, 'unmastered', '未掌握')
          this.LevelButton(point, 'fuzzy', '模糊')
          this.LevelButton(point, 'mastered', '掌握')
        }.width('100%')
        Text('手动设置优先于自动判断，恢复自动后将以历史作答为准。')
          .fontSize(11).fontColor(this.t().muted)
      }
      Text(point.source === 'auto' && point.level === 'insufficient' ?
        '再完成 ' + (2 - point.answer_count) + ' 次该知识点的有效作答，即可自动评估掌握度。' :
        point.rule + (point.source === 'manual' ? '（已人工修正）' : ''))
        .fontSize(10)
        .fontColor(this.t().muted)
        .width('100%')
    }
    .width('100%')
    .padding(12)
    .backgroundColor(this.t().panel)
    .borderRadius(8)
    .alignItems(HorizontalAlign.Start)
  }

  build() {
    List() {
      ListItem() {
        Column({ space: 12 }) {
        if (this.remoteCourseId.length === 0) {
          this.EmptyState()
        } else if (this.loading) {
          Row({ space: 8 }) {
            LoadingProgress().width(20).height(20).color(this.t().primary)
            Text('正在计算掌握度…').fontSize(12).fontColor(this.t().muted)
          }
          .padding(24)
        } else if (this.errorText.length > 0) {
          Column({ space: 8 }) {
            Text(this.errorText).fontSize(12).fontColor(this.t().bad)
            Button('重试')
              .height(36)
              .backgroundColor(this.t().primary)
              .fontColor('#FFFFFF')
              .onClick(() => this.load())
          }
          .padding(16)
          .alignItems(HorizontalAlign.Start)
        } else if (!this.loaded || this.points.length === 0) {
          this.EmptyState()
        } else {
          if (this.snapshotTime) {
            Text('离线画像 · ' + this.snapshotTime + ' · 点击刷新')
              .fontSize(12).fontColor(this.t().warn).onClick(() => { this.load(); })
          }
          if (this.pendingPapers !== 0) {
            Text('有作答未同步，当前画像可能不完整。点击重试')
              .fontSize(12).fontColor(this.t().warn).onClick(() => { this.load(); })
          }
          this.SummaryCard()
          this.WeakCard()
          Column({ space: 8 }) {
            Text('知识点掌握度')
              .fontSize(15)
              .fontWeight(FontWeight.Medium)
              .fontColor(this.t().text)
              .width('100%')
            ForEach(this.points, (point: MasteryPoint) => {
              this.PointRow(point)
            }, (point: MasteryPoint) => point.kp_id)
          }
          .width('100%')
          .padding(14)
          .backgroundColor(this.t().card)
          .borderRadius(12)
          .alignItems(HorizontalAlign.Start)
        }
        }
        .width('100%')
        .padding({ left: 16, right: 16, top: 14, bottom: 24 })
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.t().bg)
    .scrollBar(BarState.Off)
  }
}
