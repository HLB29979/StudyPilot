/**
 * 手机版知识点页：学科横向切换 + 搜索 + 知识点卡片。
 * PC/平板仍使用知踪原版三栏 KnowledgePage。
 */
import { DocumentMenu } from '../../components/DocumentMenu';
import { outline } from '../../service/StudyDocuments';
import { showKnowledge } from '../../service/SourceReader';
import { getSubjects, getKps, getQuestionCountByKp } from '../../database/AppDatabase';
import { preparePractice, currentLocalId, currentRemoteId, syncKnowledge, setCurrentCourse } from '../../service/RemoteSync';
import { KnowledgePoint, Subject } from '../../model/Entities';
import { themeOf, ThemeColors } from '../../common/Theme';

@Component
export struct KnowledgeMobilePage {
  onNavigate: (index: number) => void = () => {
  };
  @StorageLink('darkMode') darkMode: boolean = false;
  @State subjects: Subject[] = [];
  @State selected: number = 0;
  @State kps: KnowledgePoint[] = [];
  @State counts: Map<number, number> = new Map<number, number>();
  @State keyword: string = '';
  @State loading: boolean = false;
  @State syncing: boolean = false;
  @State errorText: string = '';

  t(): ThemeColors {
    return themeOf(this.darkMode);
  }

  aboutToAppear(): void {
    this.load();
  }

  async load(): Promise<void> {
    this.loading = true;
    this.errorText = '';
    try {
      this.subjects = await getSubjects();
      if (this.subjects.length === 0) {
        this.kps = [];
        return;
      }
      const remote: string = currentRemoteId();
      const current: number = currentLocalId();
      let idx: number = -1;
      for (let i = 0; i < this.subjects.length; i++) {
        if (remote.length > 0 && this.subjects[i].remoteId === remote) {
          idx = i;
          break;
        }
      }
      if (idx < 0) {
        for (let i = 0; i < this.subjects.length; i++) {
          if (this.subjects[i].id === current) {
            idx = i;
            break;
          }
        }
      }
      if (idx > 0) {
        const chosen: Subject = this.subjects[idx];
        this.subjects.splice(idx, 1);
        this.subjects.unshift(chosen);
      }
      this.selected = this.subjects[0].id;
      if (idx >= 0) {
        setCurrentCourse(this.subjects[0].id, remote, this.subjects[0].name);
      }
      await this.loadKps();
      // 服务端课程且本地还没同步过知识点：自动拉一次
      if (this.kps.length === 0) {
        await this.syncFromServer();
      }
    } catch (e) {
      this.errorText = '读取本地知识点失败：' + (e as Error).message;
    } finally {
      this.loading = false;
    }
  }

  async loadKps(): Promise<void> {
    this.kps = await getKps(this.selected);
    const map: Map<number, number> = new Map<number, number>();
    for (let i = 0; i < this.kps.length; i++) {
      const count: number = await getQuestionCountByKp(this.kps[i].id);
      map.set(this.kps[i].id, count);
    }
    this.counts = map;
  }

  async syncFromServer(): Promise<void> {
    if (this.syncing || this.selected === 0) {
      return;
    }
    this.syncing = true;
    try {
      await syncKnowledge(this.selected);
      await this.loadKps();
    } catch (e) {
      this.errorText = '同步失败：' + (e as Error).message;
    } finally {
      this.syncing = false;
    }
  }

  switchSubject(id: number): void {
    if (this.selected === id) {
      return;
    }
    this.selected = id;
    const subject = this.subjects.find((s: Subject) => s.id === id);
    if (subject) setCurrentCourse(id, subject.remoteId, subject.name);
    this.keyword = '';
    this.loadKps();
  }

  filtered(): KnowledgePoint[] {
    const key: string = this.keyword.trim().toLowerCase();
    if (key.length === 0) {
      return this.kps;
    }
    const result: KnowledgePoint[] = [];
    for (let i = 0; i < this.kps.length; i++) {
      const kp: KnowledgePoint = this.kps[i];
      if (kp.name.toLowerCase().indexOf(key) >= 0 ||
        kp.description.toLowerCase().indexOf(key) >= 0) {
        result.push(kp);
      }
    }
    return result;
  }

  countOf(kpId: number): number {
    const n = this.counts.get(kpId);
    return n === undefined ? 0 : n;
  }

  openDetail(kp: KnowledgePoint): void {
    showKnowledge(kp, () => {
      preparePractice(kp.subjectId, kp.id, []);
      this.onNavigate(4);
    });
  }

  subjectTitle(): string {
    return this.subjects.find((s: Subject) => s.id === this.selected)?.name ?? '课程';
  }

  @Builder
  EmptyState() {
    Column({ space: 10 }) {
      Text(this.subjects.length === 0 ? '还没有课程' : '这门课还没有知识点')
        .fontSize(16)
        .fontWeight(FontWeight.Medium)
        .fontColor(this.t().text)
      Text('先到「导入资料」上传课件/笔记，服务端提取知识点后会自动同步到这里。')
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

  build() {
    Column() {
      // 学科切换
      if (this.subjects.length > 0) {
        Scroll() {
          Row({ space: 8 }) {
            ForEach(this.subjects, (s: Subject) => {
              Text(s.name)
                .fontSize(13)
                .fontColor(this.selected === s.id ? '#FFFFFF' : this.t().subText)
                .padding({ left: 14, right: 14, top: 8, bottom: 8 })
                .backgroundColor(this.selected === s.id ? this.t().primary : this.t().chipBg)
                .borderRadius(16)
                .maxLines(1)
                .onClick(() => {
                  this.switchSubject(s.id);
                })
            }, (s: Subject) => s.id.toString())
          }
          .padding({ left: 16, right: 16, top: 12, bottom: 8 })
        }
        .scrollable(ScrollDirection.Horizontal)
        .scrollBar(BarState.Off)
        .width('100%')

        Row({ space: 8 }) {
          TextInput({ placeholder: '搜索知识点', text: this.keyword })
            .layoutWeight(1)
            .height(38)
            .fontSize(13)
            .onChange((value: string) => {
              this.keyword = value;
            })
          Text(this.syncing ? '同步中…' : '⟳')
            .fontSize(16)
            .fontColor(this.t().primary)
            .width(38)
            .height(38)
            .textAlign(TextAlign.Center)
            .backgroundColor(this.t().selectedBg)
            .borderRadius(19)
            .onClick(() => {
              this.syncFromServer();
            })
        }
        .width('100%')
        .padding({ left: 16, right: 16, bottom: 8 })
      }

      if (this.kps.length && !this.loading) {
        DocumentMenu({ title: this.subjectTitle() + ' · 复习提纲', label: '预览与导出复习提纲',
          version: String(this.selected) + '_' + this.kps.length, content: () => outline(this.kps) })
          .padding({ left: 16, right: 16 })
      }
      if (this.loading) {
        Row({ space: 8 }) {
          LoadingProgress().width(20).height(20).color(this.t().primary)
          Text('正在读取知识点…').fontSize(12).fontColor(this.t().muted)
        }
        .padding(24)
      } else if (this.errorText.length > 0) {
        Text(this.errorText)
          .fontSize(12)
          .fontColor(this.t().bad)
          .padding(16)
          .width('100%')
      } else if (this.filtered().length === 0) {
        this.EmptyState()
      } else {
        List({ space: 10 }) {
          ForEach(this.filtered(), (kp: KnowledgePoint) => {
            ListItem() {
              Column({ space: 6 }) {
                Row() {
                  Text(kp.name)
                    .fontSize(15)
                    .fontWeight(FontWeight.Medium)
                    .fontColor(this.t().text)
                    .layoutWeight(1)
                    .maxLines(1)
                    .textOverflow({ overflow: TextOverflow.Ellipsis })
                  Text(`${this.countOf(kp.id)} 题`)
                    .fontSize(11)
                    .fontColor(this.t().primary)
                    .padding({ left: 8, right: 8, top: 3, bottom: 3 })
                    .backgroundColor(this.t().selectedBg)
                    .borderRadius(8)
                }
                .width('100%')
                Text(kp.description.length > 0 ? kp.description : '暂无要点')
                  .fontSize(12)
                  .fontColor(this.t().subText)
                  .maxLines(3)
                  .textOverflow({ overflow: TextOverflow.Ellipsis })
                  .width('100%')
              }
              .width('100%')
              .padding(14)
              .backgroundColor(this.t().card)
              .borderRadius(12)
              .alignItems(HorizontalAlign.Start)
              .onClick(() => {
                this.openDetail(kp);
              })
            }
          }, (kp: KnowledgePoint) => kp.id.toString())
        }
        .layoutWeight(1)
        .width('100%')
        .padding({ left: 16, right: 16, bottom: 16 })
        .scrollBar(BarState.Off)
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.t().bg)
  }
}
