/**
 * 学习画像：展示服务端按作答记录计算的掌握度、薄弱点与判断依据。
 * 这是报告 1 中的创新点「学习者画像驱动的自适应出题」的可见入口。
 */
import { promptAction } from '@kit.ArkUI';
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

  t(): ThemeColors {
    return themeOf(this.darkMode);
  }

  aboutToAppear(): void {
    this.load();
  }

  onCourseChanged(): void {
    this.load();
  }

  async load(): Promise<void> {
    if (this.remoteCourseId.length === 0) {
      this.points = [];
      this.weakPoints = [];
      this.summary = EMPTY_SUMMARY;
      this.loaded = false;
      return;
    }
    this.loading = true;
    this.errorText = '';
    try {
      const profile: ProfileResponse = await ApiClient.getProfile(this.remoteCourseId);
      this.summary = profile.summary;
      this.points = profile.points;
      this.weakPoints = profile.weak_points;
      this.loaded = true;
    } catch (err) {
      this.errorText = (err as Error).message;
    } finally {
      this.loading = false;
    }
  }

  async generate(): Promise<void> {
    if (this.generating || this.localCourseId === 0) {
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
          .enabled(!this.generating)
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
        Text(`已作答知识点 ${this.summary.answered_points} / ${this.summary.total}；样本不足 ${this.summary.insufficient}`)
          .fontSize(11)
          .fontColor(this.t().muted)
          .width('100%')
        Text('规则：连续 2 次答对=掌握；先错后对=模糊；再错=未掌握')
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
        Text('暂无薄弱点，继续练习积累样本吧。')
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
        Text(point.label)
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
      Text(point.rule + (point.source === 'manual' ? '（已人工修正）' : ''))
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
