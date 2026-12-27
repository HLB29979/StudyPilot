/**
 * 应用主框架：宽屏侧边栏 + 窄屏底部导航（一次开发，多端自适应）。
 *
 * 页面编号（与 Sidebar 保持一致）：
 * 0 概览 / 1 导入资料 / 2 知识点 / 3 知识图谱 / 4 练习自测
 * 5 错题本 / 6 趋势分析 / 7 学习画像 / 8 复习计划 / 9 设置
 */
import { promptAction, mediaquery } from '@kit.ArkUI';
import { Sidebar } from '../components/Sidebar';
import { HomePage } from './home/HomePage';
import { ImportPage } from './import/ImportPage';
import { KnowledgePage } from './knowledge/KnowledgePage';
import { KnowledgeMobilePage } from './knowledge/KnowledgeMobilePage';
import { GraphPage } from './graph/GraphPage';
import { PracticePage } from './practice/PracticePage';
import { WrongBookPage } from './wrongbook/WrongBookPage';
import { TrendPage } from './trend/TrendPage';
import { ProfilePage } from './profile/ProfilePage';
import { ReviewPage } from './review/ReviewPage';
import { SettingsPage } from './settings/SettingsPage';
import { themeOf, ThemeColors } from '../common/Theme';

/** 内容区最大宽度（vp），超宽屏时限宽居中避免过度拉伸 */
const MAX_CONTENT_W = 1280;
/** 窄屏断点（vp）：手机/折叠屏用底部导航 */
const PHONE_BREAKPOINT = '(width < 600vp)';

interface NavItem {
  icon: string;
  label: string;
}

const PHONE_NAV: NavItem[] = [
  { icon: '🏠', label: '概览' },
  { icon: '📥', label: '导入' },
  { icon: '✏️', label: '练习' },
  { icon: '🧭', label: '画像' },
  { icon: '⚙️', label: '设置' }
];
const PHONE_INDEX: number[] = [0, 1, 4, 7, 9];

@Entry
@Component
struct Index {
  @StorageLink('studyPage') selected: number = 0;
  @StorageLink('studyMessage') @Watch('showMessage') message: string = '';

  showMessage(): void {
    if (this.message.length > 0) {
      promptAction.showToast({ message: this.message, duration: 3000 });
      this.message = '';
    }
  }
  @State collapsed: boolean = false;
  @State isPhone: boolean = false;
  @StorageLink('darkMode') darkMode: boolean = false;
  @StorageLink('currentCourseTitle') currentCourse: string = '';
  /** 窗口内容区宽度（vp），超宽屏限宽居中 */
  @State contentW: number = MAX_CONTENT_W;
  private phoneQuery: mediaquery.MediaQueryListener = mediaquery.matchMediaSync(PHONE_BREAKPOINT);

  t(): ThemeColors {
    return themeOf(this.darkMode);
  }

  aboutToAppear(): void {
    this.showMessage();
    this.isPhone = this.phoneQuery.matches;
    this.phoneQuery.on('change', (result: mediaquery.MediaQueryResult) => {
      this.isPhone = result.matches;
    });
  }

  aboutToDisappear(): void {
    this.phoneQuery.off('change');
  }

  contentWidth(): number {
    return this.contentW > MAX_CONTENT_W ? MAX_CONTENT_W : this.contentW;
  }

  navigate(index: number): void {
    this.collapsed = false;
    this.selected = index;
  }

  build() {
    Column() {
      Row() {
        if (!this.isPhone) {
          Sidebar({
            selected: this.selected,
            onSelect: (i: number) => {
              this.navigate(i);
            },
            collapsed: this.collapsed
          })
        }

        Row() {
          Column() {
            // 顶部工具栏
            Row() {
              if (!this.isPhone) {
                Text('☰')
                  .fontSize(18)
                  .padding(8)
                  .onClick(() => {
                    this.collapsed = !this.collapsed;
                  })
                  .margin({ right: 8 })
              }
              Text(this.getTitle())
                .fontSize(16)
                .fontWeight(FontWeight.Medium)
                .fontColor(this.t().text)
              Blank()
              if (this.currentCourse.length > 0) {
                Text(this.currentCourse)
                  .fontSize(12)
                  .fontColor(this.t().primary)
                  .maxLines(1)
                  .textOverflow({ overflow: TextOverflow.Ellipsis })
                  .constraintSize({ maxWidth: 180 })
                  .padding({ left: 8, right: 8, top: 4, bottom: 4 })
                  .backgroundColor(this.t().selectedBg)
                  .borderRadius(10)
              }
            }
            .width('100%')
            .height(52)
            .padding({ left: 16, right: 16 })
            .backgroundColor(this.t().card)
            .border({ width: { bottom: 1 }, color: this.t().border })

            // 页面区
            Row() {
              Stack() {
                if (this.selected === 0) {
                  HomePage({
                    onNavigate: (i: number) => {
                      this.navigate(i);
                    }
                  })
                } else if (this.selected === 1) {
                  ImportPage({
                    onNavigate: (i: number) => {
                      this.navigate(i);
                    }
                  })
                } else if (this.selected === 2) {
                  if (this.isPhone) {
                    KnowledgeMobilePage({
                      onNavigate: (i: number) => {
                        this.navigate(i);
                      }
                    })
                  } else {
                    KnowledgePage()
                  }
                } else if (this.selected === 3) {
                  GraphPage({
                    onNavigate: (i: number) => {
                      this.navigate(i);
                    }
                  })
                } else if (this.selected === 4) {
                  PracticePage({
                    onNavigate: (i: number) => {
                      this.navigate(i);
                    }
                  })
                } else if (this.selected === 5) {
                  WrongBookPage({ onNavigate: (i: number) => { this.navigate(i); } })
                } else if (this.selected === 6) {
                  TrendPage()
                } else if (this.selected === 7) {
                  ProfilePage({
                    onNavigate: (i: number) => {
                      this.navigate(i);
                    }
                  })
                } else if (this.selected === 8) {
                  ReviewPage({ onNavigate: (i: number) => { this.navigate(i); } })
                } else {
                  SettingsPage()
                }
              }
              .width('100%')
              .height('100%')
              .alignContent(Alignment.TopStart)
            }
            .layoutWeight(1)
            .width('100%')
          }
          .width(this.contentWidth())
          .height('100%')
        }
        .layoutWeight(1)
        .width('100%')
        .height('100%')
        .justifyContent(FlexAlign.Center)
        .onAreaChange((_oldArea: Area, newArea: Area) => {
          const w = Number(newArea.width);
          if (!isNaN(w) && Math.abs(w - this.contentW) > 1) {
            this.contentW = w;
          }
        })
      }
      .layoutWeight(1)
      .width('100%')

      // 窄屏底部导航
      if (this.isPhone) {
        Row() {
          ForEach(PHONE_NAV, (item: NavItem, index: number) => {
            Column({ space: 2 }) {
              Text(item.icon)
                .fontSize(18)
              Text(item.label)
                .fontSize(10)
                .fontColor(this.selected === PHONE_INDEX[index] ? this.t().primary : this.t().muted)
            }
            .layoutWeight(1)
            .height(56)
            .justifyContent(FlexAlign.Center)
            .onClick(() => {
              this.navigate(PHONE_INDEX[index]);
            })
          }, (item: NavItem, index: number) => `${index}_${item.label}`)
        }
        .width('100%')
        .backgroundColor(this.t().card)
        .border({ width: { top: 1 }, color: this.t().border })
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.t().bg)
  }

  getTitle(): string {
    const titles: string[] = [
      '首页概览', '导入资料', '知识点管理', '知识图谱', '练习自测',
      '错题本', '趋势分析', '学习画像', '复习计划', '设置'
    ];
    return titles[Math.min(this.selected, titles.length - 1)];
  }
}
