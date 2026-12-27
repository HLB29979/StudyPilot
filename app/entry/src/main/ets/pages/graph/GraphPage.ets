/**
 * 知识图谱：读取服务端知识点与关系，Canvas 环形布局可视化，下方给出关系明细。
 */
import { cachedGraph } from '../../service/StudyDocuments';
import { preparePractice } from '../../service/RemoteSync';
import { getKpByRemoteId, setMeta } from '../../database/AppDatabase';
import { showPoint } from '../../service/SourceReader';
import { ApiClient } from '../../service/ApiClient';
import { themeOf, ThemeColors } from '../../common/Theme';
import { KnowledgeGraph, KnowledgePoint, Relation } from '../../model/Knowledge';

@Component
export struct GraphPage {
  onNavigate: (index: number) => void = () => {
  };
  @StorageLink('darkMode') darkMode: boolean = false;
  @StorageLink('currentCourseRemoteId') @Watch('onCourseChanged') remoteCourseId: string = '';
  @StorageLink('currentCourseTitle') courseTitle: string = '';
  @State points: KnowledgePoint[] = [];
  @State relations: Relation[] = [];
  @State loading: boolean = false;
  @State errorText: string = '';
  @State canvasW: number = 800;
  @State canvasH: number = 460;
  @State canvasReady: boolean = false;
  @State offline: boolean = false;
  private nodeX: number[] = [];
  private nodeY: number[] = [];

  async openNode(x: number, y: number): Promise<void> {
    let best = -1;
    let distance = 34;
    for (let i = 0; i < this.nodeX.length; i++) {
      const d = Math.hypot(this.nodeX[i] - x, this.nodeY[i] - y);
      if (d < distance) {
        best = i;
        distance = d;
      }
    }
    if (best < 0 || !this.points[best]) return;
    const point = this.points[best];
    const kp = await getKpByRemoteId(point.id);
    if (!kp) {
      showPoint(this.remoteCourseId, point.title, point.description, point.sources);
      return;
    }
    showPoint(this.remoteCourseId, point.title, point.description, point.sources, () => {
      preparePractice(kp.subjectId, kp.id, []);
      this.onNavigate(4);
    });
  }
  private settings: RenderingContextSettings = new RenderingContextSettings(true);
  private ctx: CanvasRenderingContext2D = new CanvasRenderingContext2D(this.settings);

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
      this.relations = [];
      this.errorText = '';
      return;
    }
    this.loading = true;
    this.errorText = '';
    try {
      const course = this.remoteCourseId;
      const graph: KnowledgeGraph = await ApiClient.getKnowledge(course);
      if (course !== this.remoteCourseId) return;
      this.offline = false;
      await setMeta('graph:' + course, JSON.stringify(graph));
      this.points = graph.knowledge_points;
      this.relations = graph.relations;
      this.draw();
    } catch (err) {
      const saved = await cachedGraph(this.remoteCourseId);
      if (saved) {
        this.offline = true;
        this.points = saved.knowledge_points;
        this.relations = saved.relations;
        this.draw();
      } else {
        this.errorText = (err as Error).message;
      }
    } finally {
      this.loading = false;
    }
  }

  indexOf(kpId: string): number {
    for (let i = 0; i < this.points.length; i++) {
      if (this.points[i].id === kpId) {
        return i;
      }
    }
    return -1;
  }

  titleOf(kpId: string): string {
    const idx: number = this.indexOf(kpId);
    return idx < 0 ? kpId : this.points[idx].title;
  }

  typeLabel(type: string): string {
    if (type === 'prerequisite') {
      return '前置依赖';
    }
    if (type === 'composition') {
      return '组成关系';
    }
    if (type === 'error') {
      return '易错关联';
    }
    return type;
  }

  /** 环形布局：知识点均匀分布在圆上，关系画弦 */
  draw(): void {
    if (!this.canvasReady) {
      return;
    }
    const ctx = this.ctx;
    const w: number = this.canvasW;
    const h: number = this.canvasH;
    const t: ThemeColors = this.t();
    ctx.clearRect(0, 0, w, h);

    const n: number = this.points.length;
    if (n === 0) {
      ctx.fillStyle = t.muted;
      ctx.font = '22px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('导入资料后，这里会出现知识点关系图', w / 2, h / 2);
      return;
    }

    const cx: number = w / 2;
    const cy: number = h / 2;
    // 椭圆分布：利用手机竖向空间，避免知识点挤在中间
    const rx: number = Math.max(70, w / 2 - 58);
    const ry: number = Math.max(95, h / 2 - 72);
    const xs: number[] = [];
    const ys: number[] = [];
    for (let i = 0; i < n; i++) {
      const angle: number = -Math.PI / 2 + i * (Math.PI * 2) / n;
      xs.push(cx + rx * Math.cos(angle));
      ys.push(cy + ry * Math.sin(angle));
    }

    // 关系边：同一对知识点只画一条，避免重复关系叠线
    this.nodeX = xs;
    this.nodeY = ys;
    const drawn: Set<string> = new Set<string>();
    for (let i = 0; i < this.relations.length; i++) {
      const rel: Relation = this.relations[i];
      const a: number = this.indexOf(rel.source);
      const b: number = this.indexOf(rel.target);
      if (a < 0 || b < 0) {
        continue;
      }
      const key: string = a < b ? `${a}-${b}` : `${b}-${a}`;
      if (drawn.has(key)) {
        continue;
      }
      drawn.add(key);
      ctx.beginPath();
      ctx.moveTo(xs[a], ys[a]);
      ctx.lineTo(xs[b], ys[b]);
      ctx.strokeStyle = rel.type === 'error' ? t.bad : (rel.type === 'composition' ? t.warn : t.chart1);
      ctx.lineWidth = 1.4;
      ctx.globalAlpha = 0.55;
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    // 节点
    for (let i = 0; i < n; i++) {
      ctx.beginPath();
      ctx.arc(xs[i], ys[i], 22, 0, Math.PI * 2);
      ctx.fillStyle = t.primary;
      ctx.fill();
      ctx.strokeStyle = t.card;
      ctx.lineWidth = 3;
      ctx.stroke();

      ctx.fillStyle = '#FFFFFF';
      ctx.font = '22px sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(`${i + 1}`, xs[i], ys[i]);

      const title: string = this.points[i].title;
      const label: string = title.length > 6 ? title.substring(0, 6) + '…' : title;
      ctx.font = '22px sans-serif';
      const labelW: number = ctx.measureText(label).width;
      // 标签加白底，避免被关系线穿过
      ctx.fillStyle = t.card;
      ctx.fillRect(xs[i] - labelW / 2 - 4, ys[i] + 27, labelW + 8, 28);
      ctx.fillStyle = t.text;
      ctx.textBaseline = 'top';
      ctx.fillText(label, xs[i], ys[i] + 30);
    }
  }

  @Builder
  EmptyState() {
    Column({ space: 10 }) {
      Text('还没有选择课程')
        .fontSize(16)
        .fontWeight(FontWeight.Medium)
        .fontColor(this.t().text)
      Text('先到「导入资料」选择一门课程并导入课件，知识图谱会随知识点自动生成。')
        .fontSize(12)
        .fontColor(this.t().muted)
        .textAlign(TextAlign.Center)
      Button('去导入资料')
        .height(40)
        .backgroundColor(this.t().primary)
        .fontColor('#FFFFFF')
        .onClick(() => this.onNavigate(1))
    }
    .width('100%')
    .padding(24)
    .alignItems(HorizontalAlign.Center)
  }

  @Builder
  legendDot(color: string, label: string) {
    Row({ space: 5 }) {
      Text('●')
        .fontSize(14)
        .fontColor(color)
      Text(label)
        .fontSize(11)
        .fontColor(this.t().subText)
    }
  }

  build() {
    Scroll() {
      Column({ space: 12 }) {
        if (this.remoteCourseId.length === 0) {
          this.EmptyState()
        } else {
          Row() {
            Column({ space: 2 }) {
              Text(this.courseTitle.length > 0 ? this.courseTitle : '知识图谱')
                .fontSize(18)
                .fontWeight(FontWeight.Medium)
                .fontColor(this.t().text)
              Text(`${this.points.length} 个知识点 · ${this.relations.length} 条关系`)
                .fontSize(12)
                .fontColor(this.t().muted)
            }
            .alignItems(HorizontalAlign.Start)
            .layoutWeight(1)
            Button('刷新')
              .height(34)
              .fontSize(13)
              .backgroundColor(this.t().chipBg)
              .fontColor(this.t().text)
              .onClick(() => this.load())
          }
          .width('100%')

          if (this.loading) {
            Row({ space: 8 }) {
              LoadingProgress().width(20).height(20).color(this.t().primary)
              Text('正在读取知识关系…').fontSize(12).fontColor(this.t().muted)
            }
            .padding(16)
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
          } else {
            Row({ space: 14 }) {
              this.legendDot(this.t().chart1, '前置依赖')
              this.legendDot(this.t().warn, '组成关系')
              this.legendDot(this.t().bad, '易错关联')
            }
            .width('100%')
            .padding({ left: 4, right: 4 })

            Text(this.offline ? '离线图谱 · 点击节点查看已同步的要点与来源' : '点击圆形节点查看要点、来源和关联练习')
              .fontSize(12).fontColor(this.t().muted)
            Canvas(this.ctx)
              .onClick((event: ClickEvent) => { this.openNode(event.x, event.y); })
              .width('100%')
              .height(460)
              .backgroundColor(this.t().card)
              .borderRadius(12)
              .onReady(() => {
                this.canvasReady = true;
                this.draw();
              })
              .onAreaChange((_oldArea: Area, newArea: Area) => {
                const w = Number(newArea.width);
                const h = Number(newArea.height);
                if (!isNaN(w) && w > 0) {
                  this.canvasW = w;
                }
                if (!isNaN(h) && h > 0) {
                  this.canvasH = h;
                }
                this.draw();
              })

            Column({ space: 8 }) {
              Text('关系明细')
                .fontSize(15)
                .fontWeight(FontWeight.Medium)
                .fontColor(this.t().text)
                .width('100%')
              if (this.relations.length === 0) {
                Text('当前知识点之间还没有关系边，重新导入或融合资料后再看。')
                  .fontSize(12)
                  .fontColor(this.t().muted)
                  .width('100%')
              } else {
                ForEach(this.relations, (relation: Relation) => {
                  Row() {
                    Text(`${this.titleOf(relation.source)} → ${this.titleOf(relation.target)}`)
                      .fontSize(13)
                      .fontColor(this.t().text)
                      .layoutWeight(1)
                    Text(this.typeLabel(relation.type))
                      .fontSize(11)
                      .fontColor(this.t().primary)
                  }
                  .width('100%')
                  .padding({ top: 6, bottom: 6 })
                }, (relation: Relation) => `${relation.source}_${relation.target}_${relation.type}`)
              }
            }
            .width('100%')
            .padding(14)
            .backgroundColor(this.t().card)
            .borderRadius(12)
            .alignItems(HorizontalAlign.Start)
          }
        }
      }
      .width('100%')
      .padding({ left: 16, right: 16, top: 14, bottom: 24 })
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.t().bg)
    .scrollBar(BarState.Off)
  }
}
