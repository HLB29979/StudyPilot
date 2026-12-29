// 用 DevEco 自带的 TypeScript 加载非 UI 的 ArkTS 源文件。系统服务均为本地替身。
const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const home = process.env.DEVECO_HOME || 'D:/DevEco Studio';
const ts = require(join(home, 'sdk/default/openharmony/ets/build-tools/ets-loader/node_modules/typescript'));

function load(file, imports, storage = new Map()) {
  const src = readFileSync(join(__dirname, '../entry/src/main/ets', file + '.ets'), 'utf8');
  const { outputText } = ts.transpileModule(src, {
    compilerOptions: { target: ts.ScriptTarget.ES2021, module: ts.ModuleKind.CommonJS }
  });
  const exported = {};
  const app = { get: k => storage.get(k), setOrCreate: (k, v) => storage.set(k, v) };
  new Function('exports', 'require', 'AppStorage', outputText)(exported, name => {
    assert.ok(name in imports, name);
    return imports[name];
  }, app);
  return exported;
}

test('资料时间按设备时区显示，跨日及无时区输入', () => {
  const {shortTime} = load('common/Format', {'./Utils': load('common/Utils', {})});
  const before = process.env.TZ;
  try {
    process.env.TZ = 'Asia/Shanghai';
    assert.equal(shortTime('2026-12-26T09:23:07+00:00'), '2026-12-26 17:23');
    assert.equal(shortTime('2026-12-26T18:30:00Z'), '2026-12-27 02:30');
    assert.equal(shortTime('2026-12-26T17:23:07+08:00'), '2026-12-26 17:23');
    assert.equal(shortTime('2026-12-26T17:23:07'), '2026-12-26 17:23');
    assert.equal(shortTime(''), '');
    process.env.TZ = 'UTC';
    assert.equal(shortTime('2026-12-26T09:23:07+00:00'), '2026-12-26 09:23');
  } finally {
    if (before === undefined) delete process.env.TZ;
    else process.env.TZ = before;
  }
});

test('离线选题排除旧版多解队列题，不影响合法队列题、栈题及历史题库', async () => {
  const bad = {id:1, type:0, remoteId:'old', answer:'D',
    content:'元素A、B、C、D依次入队，入队过程中允许出队，则下列出队序列中不可能出现的是（ ）。',
    options:JSON.stringify(['A、B、C、D','B、A、C、D','A、C、B、D','D、C、B、A'])};
  const bank = [bad, {...bad,id:2,content:bad.content.replace('不可能','可能'),answer:'A'},
    {...bad,id:3,content:bad.content.replaceAll('队','栈')},
    {...bad,id:4,content:'队列只允许在哪一端删除？'}];
  const service = load('service/PracticeService', {
    '../database/AppDatabase': {getQuestions:async()=>bank}, '../model/Entities':{},
    '../common/Config':{}, '../common/Utils':load('common/Utils',{}), './ReviewSignals':{}
  });
  assert.deepEqual((await service.practiceBank(1)).map(q=>q.id),[2,3,4]);
  assert.equal((await service.pickQuestions({subjectId:1,kpId:0,count:4})).length,3);
  assert.equal(bank.length,4);
});

// 系统文件接口用替身返回精确的字节数，执行真实的缓存和校验逻辑。
function fileFixture(size) {
  const calls = [];
  const fileIo = {
    OpenMode:{READ_ONLY:0},
    openSync:()=>{ calls.push('open'); return {fd:1}; },
    copyFileSync:()=>calls.push('copy'),
    closeSync:()=>calls.push('close'),
    statSync:()=>({size}),
    unlinkSync:()=>calls.push('unlink')
  };
  const {FileService} = load('service/FileService', {
    '@kit.CoreFileKit': {fileIo,picker:{DocumentSelectOptions:class {},
      DocumentViewPicker:class {async select(){return [];}}}},
    '../common/Config':load('common/Config',{})
  });
  return {FileService,calls};
}

for(const size of [0,1,20971519,20971520,20971521]) {
  test('BOUND-FILE-'+size+' 文件大小边界及缓存清理',()=>{
    const {FileService,calls}=fileFixture(size);
    const copy=()=>FileService.copyToCache({cacheDir:'/cache'},'file:///notes.TXT?test=1');
    if(size===0 || size>20971520){
      assert.throws(copy,size===0 ? /文件为空/ : /超过 20MB/);
      assert.deepEqual(calls,['open','copy','close','unlink']);
    } else {
      const file=copy();
      assert.equal(file.size,size);
      assert.equal(file.ext,'.txt');
      assert.deepEqual(calls,['open','copy','close']);
    }
  });
}

test('BOUND-TYPE 不支持的文件在复制前拒绝',()=>{
  const {FileService,calls}=fileFixture(100);
  assert.throws(()=>FileService.copyToCache({cacheDir:'/cache'},'file:///notes.csv'),/不支持/);
  assert.deepEqual(calls,[]);
});

test('BOUND-CANCEL 取消选择不复制文件',async()=>{
  const {FileService,calls}=fileFixture(100);
  assert.equal(await FileService.pickDocument({}),null);
  assert.deepEqual(calls,[]);
});

test('BOUND-RECEIPT 回执题序错乱或响应损坏时整卷保留，恢复后只清除一次',async()=>{
  const updates=[],payloads=[];
  const db={
    querySql:async()=>{
      let i=-1;
      const data=[85,'course','a',1800000000000,0,2,'','B',5];
      return {goToNextRow:()=>++i<2,close(){},getLong:n=>data[n],
        getString:n=>n===6?'q'+i:data[n]};
    },
    executeSql:async(sql,params)=>updates.push(params)
  };
  const api=load('service/PracticeHistory',{
    '../common/Config':{getBaseUrl:()=>'http://local'},
    '../database/AppDatabase':{getStore:()=>db},'../model/Entities':{},
    './ApiClient':{ApiClient:{submitAnswers:async(course,answers)=>{
      payloads.push(JSON.stringify(answers));
      if(payloads.length===1) return JSON.stringify([...answers].reverse());
      if(payloads.length===2) return '{';
      return JSON.stringify(answers);
    }}}
  });
  assert.equal(await api.retryAnswers(),1);
  assert.equal(await api.retryAnswers(),1);
  assert.deepEqual(updates,[]);
  assert.equal(await api.retryAnswers(),0);
  assert.equal(new Set(payloads).size,1);
  assert.deepEqual(updates,[[85,'http://local']]);
});

test('BOUND-DAY 午夜前待排时间跨入考试日时拒绝排程',()=>{
  const {propose}=load('service/ExamPlan',{'../common/Utils':load('common/Utils',{})});
  const points=[{kp_id:'x',title:'栈',level:'insufficient',error_count:0}];
  const run=minute=>propose('c','2027-03-01',points,[],new Date(2027,1,28,23,minute).getTime());
  assert.equal(run(54).tasks[0].task_date,'2027-02-28');
  assert.throws(()=>run(55),/复习时间/);
});

function reviewCard(tasks, forms = []) {
  const updates = [];
  const api = load('widget/ReviewSnapshot', {
    '@kit.FormKit': {
      formBindingData: {createFormBindingData: data => data},
      formProvider: {
        getPublishedRunningFormInfos: async () => forms,
        updateForm: async (id,data) => updates.push({id,data})
      }
    },
    '@kit.ArkData': {},
    '../common/Utils': load('common/Utils', {})
  });
  const store = {querySql: async () => {
    let i = -1;
    return {goToNextRow: () => ++i < tasks.length,
      getLong: col => tasks[i][col], getString: col => tasks[i][col], close() {}};
  }};
  return {api, store, updates};
}

test('卡片按本地日界分开统计今日和逾期，只刷新已发布的学舟卡片', async () => {
  const start = new Date().setHours(0,0,0,0);
  const end = new Date(start).setDate(new Date(start).getDate()+1);
  const {api,store,updates} = reviewCard([
    [start-60000,'逾期一项',''], [start,'当天零点',''], [end-1,'当天最后一项',''], [end,'明天','']
  ], [{formId:'small',formName:'StudyPilotReview'}, {formId:'other',formName:'Other'},
      {formId:'wide',formName:'StudyPilotReview'}]);
  await api.refreshCards(store);
  assert.deepEqual(updates.map(x=>x.id),['small','wide']);
  for (const {data} of updates) {
    assert.equal(data.total,'2');
    assert.equal(data.overdue,'1 逾期');
    assert.equal(data.lead,'逾期 23:59');
    assert.equal(data.detail,'逾期一项');
  }
});

test('卡片无任务时显示空状态，只有未来任务时显示最早一项且今日计数为零', async () => {
  const tasks = [];
  const {api,store} = reviewCard(tasks);
  assert.equal((await api.snapshot(store)).lead,'今天没有待办');
  const now = new Date();
  const tomorrow = new Date(now.getFullYear(),now.getMonth(),now.getDate()+1,9).getTime();
  tasks.push([tomorrow,'队列 · 样本不足 · 回顾要点','exam_old'],[tomorrow+3600000,'栈','']);
  const next = await api.snapshot(store);
  assert.equal(next.total,'0');
  assert.equal(next.overdue,'');
  assert.match(next.lead,/09:00$/);
  assert.equal(next.detail,'队列 · 待评估 · 回顾要点');
});

function reminders(limit = Infinity) {
  const state = new Map();
  const scheduled = new Map();
  const tasks = [];
  let enabled = false;
  let id = 0;
  const api = load('service/ReviewSignals', {
    '@kit.ArkData': {},
    '@kit.NotificationKit': { notificationManager: {
      SlotType: { SERVICE_INFORMATION: 1 },
      isNotificationEnabled: async () => enabled,
      requestEnableNotification: async () => {}
    } },
    '@kit.BackgroundTasksKit': { reminderAgentManager: {
      ReminderType: { REMINDER_TYPE_CALENDAR: 1 },
      getAllValidReminders: async () => Array.from(scheduled, ([reminderId, reminderReq]) => ({ reminderId, reminderReq })),
      publishReminder: async request => {
        if (scheduled.size >= limit) throw Object.assign(new Error('limit'), {code:1700002});
        scheduled.set(++id, request);
      },
      updateReminder: async (key, request) => scheduled.set(key, request),
      cancelReminder: async key => scheduled.delete(key)
    } },
    '../database/AppDatabase': {
      getStore: () => ({}), getReviewTasks: async () => tasks,
      getMeta: async k => state.get(k), setMeta: async (k,v) => state.set(k,v)
    },
    '../widget/ReviewSnapshot': { refreshCards: async () => {} }
  }, state);
  return { api, state, scheduled, tasks, allow: () => { enabled = true; } };
}

test('拒绝通知权限不会开启提醒', async () => {
  const { api, state, scheduled } = reminders();
  await assert.rejects(api.setNotifications({}, true));
  assert.ok(!state.get('reviewNotify'));
  assert.equal(scheduled.size, 0);
});

test('系统通知已授权但代理提醒额度为零，开关保持关闭且提示在刷新后保留', async () => {
  const {api,state,scheduled,tasks,allow} = reminders(0);
  allow();
  tasks.push({dueAt:Date.now()+240000});
  await api.setNotifications({},true);
  await api.refreshReviewSignals();
  assert.equal(state.get('reviewNotify'),false);
  assert.notEqual(state.get('reviewNotifyEnabled'),'1');
  assert.match(state.get('reviewNotifyHint'),/代理提醒额度.*1700002/);
  assert.equal(scheduled.size,0);
});

test('开启时部分发布失败会撤回已排时段，保留其他提醒并允许再次开启', async () => {
  const {api,state,scheduled,tasks,allow} = reminders(2);
  allow();
  scheduled.set(-1,{notificationId:20});
  tasks.push({dueAt:Date.now()+180000},{dueAt:Date.now()+300000});
  await api.setNotifications({},true);
  assert.deepEqual([...scheduled.keys()],[-1]);
  assert.equal(state.get('reviewNotify'),false);
  tasks.pop();
  await api.setNotifications({},true);
  assert.equal(state.get('reviewNotify'),true);
  assert.equal(state.get('reviewNotifyEnabled'),'1');
  assert.match(state.get('reviewNotifyHint'),/已安排 1 个时段/);
  await api.setNotifications({},false);
  assert.equal(state.get('reviewNotify'),false);
  assert.equal(state.get('reviewNotifyEnabled'),'0');
  assert.deepEqual([...scheduled.keys()],[-1]);
});

test('合并同分钟提醒，重排不重复，删除任务和关闭开关时只撤销学舟复习提醒', async () => {
  const { api, scheduled, tasks, allow } = reminders();
  allow();
  scheduled.set(-1, { notificationId: 20 });
  const dueAt = Date.now() + 120000;
  tasks.push({dueAt}, {dueAt}, {dueAt: Date.now() - 1000});
  await api.setNotifications({}, true);
  assert.match(scheduled.get(1).content, /2 项/);
  assert.equal(scheduled.get(1).wantAgent.parameters.studyRoute, 'review');
  tasks.shift();
  await Promise.all([api.refreshReviewSignals(), api.refreshReviewSignals()]);
  assert.equal(scheduled.size, 2);
  assert.match(scheduled.get(1).content, /1 项/);
  tasks[0].dueAt += 86400000;
  await api.refreshReviewSignals();
  assert.ok(!scheduled.has(1) && scheduled.has(2));
  tasks.length = 0;
  await api.refreshReviewSignals();
  assert.equal(scheduled.size, 1);
  tasks.push({dueAt});
  await api.refreshReviewSignals();
  await api.setNotifications({}, false);
  assert.deepEqual([...scheduled.keys()], [-1]);
});

test('超过 20 个时段时优先最近的时段，完成后补位', async () => {
  const { api, scheduled, tasks, allow } = reminders();
  allow();
  const start = Math.floor(Date.now()/60000) + 3;
  for (let i = 20; i >= 0; i--) tasks.push({dueAt: (start+i)*60000});
  await api.setNotifications({}, true);
  assert.equal(scheduled.size, 20);
  const ids = () => [...scheduled.values()].map(req => req.notificationId);
  assert.equal(Math.max(...ids()) - Math.min(...ids()), 19);
  const first = Math.min(...ids());
  tasks.pop();
  await api.refreshReviewSignals();
  assert.equal(scheduled.size, 20);
  assert.equal(Math.min(...ids()), first+1);
  assert.equal(Math.max(...ids()), first+20);
});

function device(enabled, objects = { create: () => { throw Error('offline'); } }) {
  const state = new Map([['handoffEnabled', enabled]]);
  const api = load('service/StudyContinuation', {
    '@kit.ArkData': { distributedDataObject: objects },
    '@kit.AbilityKit': {
      abilityAccessCtrl: { createAtManager: () => ({checkAccessTokenSync: () => 0}) },
      AbilityConstant: { OnContinueResult: {REJECT: 0, AGREE: 1} },
      wantConstant: {Params: { SUPPORT_CONTINUE_PAGE_STACK_KEY: 'stack', SUPPORT_CONTINUE_SOURCE_EXIT_KEY: 'exit' }}
    },
    '../database/AppDatabase': { getSubjectByRemoteId: async () => ({id: 2, name: '数据结构'}) },
    './RemoteSync': {
      currentRemoteId: () => 'course_a', syncStudyData: async id => state.set('course', id),
      setCurrentCourse: id => state.set('local', id)
    }
  }, state);
  return {api, state};
}

const context = {applicationInfo: {accessTokenId: 1}};
test('分布式对象不可用时从接续参数恢复题序、作答、时间和交卷标识', async () => {
  const from = device(true);
  const to = device(true);
  from.state.set('studyPage', 4);
  const paper = Object.assign(new from.api.PaperDraft(), {
    course: 'course_a', keys: ['q2','q1'], answers: ['C',''], index: 1, spent: [30,5],
    attempt: 'paper_1', mode: 1, minutes: 10, finishAt: Date.now()+565000
  });
  from.api.trackPaper(() => paper);
  const parameters = {targetDevice: 'peer'};
  assert.equal(await from.api.continueStudy(context, parameters), 1);
  await to.api.resumeStudy(context, {parameters});
  assert.equal(to.state.get('studyPage'), 4);
  assert.equal(to.state.get('course'), 'course_a');
  assert.deepEqual(to.api.takePaper(), {...paper});
  assert.equal(to.api.takePaper(), undefined);
});

test('接续开关、日历日期和接收端未交卷保护', async () => {
  const from = device(true);
  const to = device(false);
  from.state.set('studyPage', 8);
  from.state.set('calendarDay', 1798761600000);
  const parameters = {};
  assert.equal(await to.api.continueStudy(context, parameters), 0);
  await from.api.continueStudy(context, parameters);
  await assert.rejects(to.api.resumeStudy(context, {parameters}), /开启/);
  to.state.set('handoffEnabled', true);
  to.api.trackPaper(() => new to.api.PaperDraft());
  await assert.rejects(to.api.resumeStudy(context, {parameters}), /未交卷/);
  assert.ok(!to.state.has('studyPage'));
  to.api.trackPaper();
  await to.api.resumeStudy(context, {parameters});
  assert.equal(to.state.get('calendarDay'), 1798761600000);
  assert.equal(to.state.get('studyPage'), 8);
  assert.equal(to.state.get('local'), 2);
});

test('通过分布式对象恢复导航，分布式对象内只含位置字段', async () => {
  const saved = new Map();
  const objects = {
    genSessionId: () => 'session-1',
    create: (_, src) => ({
      position: src.position, on() {}, off() {},
      async setSessionId(id) {
        this.session = id;
        if (saved.has(id)) this.position = saved.get(id);
      },
      async save() { saved.set(this.session, this.position); }
    })
  };
  const from = device(true, objects);
  const to = device(true, objects);
  from.state.set('studyPage', 7);
  const parameters = {targetDevice: 'peer'};
  await from.api.continueStudy(context, parameters);
  assert.deepEqual(JSON.parse(saved.get('session-1')), {page:7, index:0, day:0});
  parameters.studyPosition = JSON.stringify({page: 0, index: 0, day: 0});
  await to.api.resumeStudy(context, {parameters});
  assert.equal(to.state.get('studyPage'), 7);
});

test('在线错题回写稳定任务编号，同步删除不影响本机任务和其他课程', async () => {
  const linked = [], deleted = [], received = [];
  const api = load('service/RemoteSync', {
    './PracticeHistory': { retryAnswers: async () => 0 },
    './ReviewSignals': {queueRefresh() {}},
    '../common/Utils': load('common/Utils', {}),
    '../database/AppDatabase': {
      getSubjectRemoteId: async () => 'course_a',
      getKps: async () => [{id: 8, name: '栈', remoteId: 'kp_1'}],
      setReviewTaskRemoteId: async (...args) => linked.push(args),
      getReviewTasks: async () => [
        {remoteId: 'removed', courseRemoteId: 'course_a'},
        {remoteId: 'other', courseRemoteId: 'course_b'},
        {remoteId: '', courseRemoteId: 'course_a'}
      ],
      deleteReviewTaskByRemote: async id => deleted.push(id),
      getKpByRemoteId: async () => ({id: 8}),
      upsertReviewTaskByRemote: async (...args) => received.push(args)
    },
    './ApiClient': {ApiClient: {
      createPlanTasks: async (course, tasks) => ({tasks}),
      listPlanTasks: async () => [
        {id: 'new', title: '栈', kp_id: 'kp_1', due_at: 1798801200000, stage: 2}
      ]
    }}
  });
  await api.pushPracticeReviews(5, [{id: 12, knowledgePointId: 8, dueAt: 1798801200000}], 'abc');
  assert.deepEqual(linked, [[12, 'task_abc_0', 'course_a']]);
  await api.syncPlan(5);
  assert.deepEqual(received, [['new', 8, 1798801200000, 2, '栈', 'course_a']]);
  assert.deepEqual(deleted, ['removed']);
});

test('考前预览按掌握度和错题数排序，保护人工调整，首项在未来且早于考试', () => {
  const {propose, validDate} = load('service/ExamPlan', {'../common/Utils': load('common/Utils', {})});
  assert.equal(validDate('2027-02-29'), false);
  assert.equal(validDate('2028-02-29'), true);
  const now = new Date(2027, 1, 24, 20, 40).getTime();
  const points = [
    {kp_id:'a', level:'mastered', error_count:0},
    {kp_id:'b', level:'unmastered', error_count:2},
    {kp_id:'c', level:'fuzzy', error_count:5},
    {kp_id:'d', level:'unmastered', error_count:4}
  ];
  const plan = propose('ch', '2027-03-02', points, [{id:'exam_ch_c', manual:1}], now);
  assert.deepEqual(plan.tasks.map(t => t.kp_id), ['d','b','a']);
  assert.equal(plan.kept, 1);
  const legacy = {kp_id:'x', title:'排序', level:'insufficient', label:'样本不足', error_count:0};
  const oldPlan = propose('ch', '2027-03-02', [legacy], [], now);
  assert.equal(oldPlan.tasks[0].title, '排序 · 待评估 · 回顾要点');
  const {reviewTitle, masteryLabel} = load('common/Utils', {});
  assert.equal(masteryLabel('fuzzy','模糊'), '模糊');
  assert.equal(reviewTitle('exam_ch_x', '排序 · 样本不足 · 回顾要点'), '排序 · 待评估 · 回顾要点');
  assert.equal(reviewTitle('exam_ch_x', '栈 · 样本不足 · 复盘错题'), '栈 · 待评估 · 复盘错题');
  assert.equal(reviewTitle('手写', '排序 · 样本不足 · 回顾要点'), '排序 · 样本不足 · 回顾要点');
  assert.ok(plan.tasks.every(t => t.due_at > now && t.task_date < '2027-03-02'));
  assert.throws(() => propose('ch', '2027-02-24', points, [], now));
});

test('断网补传沿用原交卷时间和题序，收到整批回执后才出队', async () => {
  const calls = [], updates = [];
  const makeRows = () => {
    let index = -1;
    const values = [12, 'course', 'attempt', 1800000000000, 1, 2, 'q', 'B', 10];
    return { goToNextRow: () => ++index < 2, close() {}, getLong: i => values[i],
      getString: i => i === 6 ? 'q' + index : values[i] };
  };
  const db = {querySql: async () => makeRows(), executeSql: async (sql, params) => updates.push(params)};
  const api = load('service/PracticeHistory', {
    '../common/Config': {getBaseUrl: () => 'http://local'},
    '../database/AppDatabase': { getStore: () => db },
    '../model/Entities': {},
    './ApiClient': {ApiClient:{submitAnswers: async (course, answers) => {
      calls.push(answers);
      if (calls.length === 1) throw Error('offline');
      if (calls.length === 2) return '[]';
      return JSON.stringify(answers);
    }}}
  });
  assert.equal(await api.retryAnswers(),1);
  assert.equal(await api.retryAnswers(),1);
  assert.deepEqual(updates, []);
  assert.equal(await api.retryAnswers(),0);
  assert.deepEqual(calls[0], calls[2]);
  assert.equal(calls[2][1].client_event_id,'attempt_1');
  assert.equal(calls[2][1].answered_at,new Date(1800000000000).toISOString());
  assert.deepEqual(updates, [[12,'http://local']]);
});

test('按原场次和题号恢复历史与错题，重复同步不再导入', async () => {
  const papers = [], answers = [];
  const history = ['q7','q2'].map((q, i) => ({attempt_id:'abc', position:i, question_id:q,
    response:'C', mode:1, spent_seconds:25, result:i ? 'incorrect' : 'correct', answered_at:'2027-01-01T00:00:00Z'}));
  const db = {beginTransaction() {}, commit() {}, rollBack() { throw Error('rollback'); },
    async querySql() {
      let i = -1;
      return {goToNextRow: () => ++i < papers.length, getString: () => papers[i].attempt, close() {}};
    }};
  const api = load('service/PracticeHistory', {
    '../common/Config': {},
    '../database/AppDatabase': {
      getStore: () => db, getQuestions: async () => [{id:1,remoteId:'q2'},{id:2,remoteId:'q7'}],
      insertPractice: async p => papers.push(p), insertPracticeItem: async i => answers.push(i)
    },
    '../model/Entities': load('model/Entities', {}),
    './ApiClient': {ApiClient: {getHistory: async () => history}}
  });
  assert.equal(await api.restoreHistory(3,'course'),1);
  assert.equal(await api.restoreHistory(3,'course'),0);
  assert.equal(papers[0].pending,0);
  assert.equal(papers[0].correctCount,1);
  assert.deepEqual(answers.map(a => a.questionId),[2,1]);
  assert.equal(answers[1].isCorrect,0);
  assert.equal(answers[1].spentSeconds,25);
});

test('画像生成后只消费本批有效题号，重复读取不会再次开卷', async () => {
  const api = load('service/RemoteSync', {
    './PracticeHistory': {retryAnswers: async () => 0},
    './ReviewSignals': {}, '../common/Utils': {},
    '../database/AppDatabase': {
      getSubjectRemoteId: async () => 'course', getKpByRemoteId: async () => ({id:7,subjectId:4}),
      upsertQuestionByRemote: async (_, id) => id === 'a' ? 36 : 39, setMeta: async () => {}
    },
    './ApiClient': {ApiClient: {
      getKnowledge: async () => ({knowledge_points:[]}),
      generateCourseExercise: async () => ({questions:[
        {id:'a', type:'choice', knowledge_point_id:'kp', question:'a',answer:'A'},
        {id:'x', type:'choice', knowledge_point_id:null},
        {id:'b', type:'choice', knowledge_point_id:'kp', question:'b',answer:'B'}
      ]})
    }}
  });
  assert.equal(await api.generateQuestions(4,10),2);
  assert.deepEqual(api.takePractice().ids,[36,39]);
  assert.equal(api.takePractice(),undefined);
});

test('升级前缓存中的带前缀答案、全角答案和无前缀选项文本可归一', () => {
  const {choiceAnswer} = load('common/Utils', {});
  for (const answer of ['栈','B. 栈','Ｂ．栈','b']) {
    assert.equal(choiceAnswer(answer, '["队列","栈"]'), 'B');
  }
  assert.equal(choiceAnswer('栈', '["A. 栈","B. 栈"]'), '栈');
});

test('离线提纲保留来源位置，习题导出保留答案和解析，计划保留时刻与轮次', async () => {
  const utils = load('common/Utils', {});
  const graph = {
    knowledge_points: [{id:'kp',sources:[{material_name:'课堂笔记',location_label:'第 3 页'}]}],
    relations:[]
  };
  const docs = load('service/StudyDocuments', {
    '../common/Utils': utils,
    '../database/AppDatabase': {getSubjectRemoteId: async () => 'course', getMeta: async () => JSON.stringify(graph)}
  });
  const outline = await docs.outline([{subjectId:1,remoteId:'kp',name:'栈',description:'后进先出'}]);
  assert.match(outline,/课堂笔记 · 第 3 页/);
  assert.match(docs.exercises([{type:0,options:'["队列","栈"]',content:'问题',answer:'B',explanation:'说明'}]),
    /B\. 栈[\s\S]*参考答案  B[\s\S]*解析  说明/);
  const text = docs.schedule([{dueAt:new Date(2027,0,8,21,15).getTime(),note:'例题',stage:1,kpName:'栈'}]);
  assert.match(text, /21:15  栈 · 第 2 轮 · 例题/);
});

function subjectPlanner() {
  return load('service/SubjectPlan',{'../common/Utils':load('common/Utils',{})});
}
test('按学科排程先复习易错点，再覆盖未练习和已做对的知识点',()=>{
  const {dailyReviews}=subjectPlanner();
  const points=[1,2,3,4,5,6,7,8].map(id=>({id,sortOrder:id}));
  const original=points.slice();
  const rows=dailyReviews(points,[{kpId:8,score:67,wrong:2},{kpId:1,score:0,wrong:0}],new Date(2027,0,31,19).getTime(),3);
  assert.deepEqual(rows.map(r=>r.point.id),[8,2,3,4,5,6,7,1]);
  assert.deepEqual(rows.map(r=>new Date(r.due).getDate()),[31,31,31,1,1,1,2,2]);
  assert.deepEqual(points,original);
});
test('知识点不足时轮换，跨年仍保持选定时间，空学科不写计划',()=>{
  const {dailyReviews}=subjectPlanner();
  const start=new Date(2026,11,30,9,15).getTime();
  const rows=dailyReviews([{id:1},{id:2}],[],start,7);
  assert.deepEqual(rows.map(r=>r.point.id),[1,2,1,2,1,2,1]);
  assert.equal(new Date(rows[2].due).getFullYear(),2027);
  assert.ok(rows.every(r=>new Date(r.due).getHours()===9&&new Date(r.due).getMinutes()===15));
  assert.deepEqual(dailyReviews([],[],start,3),[]);
});
test('同一计划不重复，不覆盖已完成或手动顺延的任务',()=>{
  const {dailyReviews,newDailyTasks}=subjectPlanner();
  const rows=dailyReviews([{id:1,name:'栈',remoteId:'kp1'}],[],new Date(2027,0,1,9).getTime(),3);
  const first=newDailyTasks('subject1',rows,[],'');
  assert.equal(first.length,3);
  assert.deepEqual(newDailyTasks('subject1',rows,first,''),[]);
  const prior=[{...first[0],status:'done'},{...first[1],manual:1,task_date:'2027-02-01'}];
  assert.deepEqual(newDailyTasks('subject1',rows,prior,''),[first[2]]);
  assert.throws(()=>newDailyTasks('subject1',[{point:{},due:rows[0].due}],[],''),/同步/);
});
test('整体趋势合并不同学科、保留同日场次、忽略空卷，只取最近十场',async()=>{
  const sessions=Array.from({length:12},(_,i)=>({createdTime:100,id:i,subjectId:i%2,totalCount:12,correctCount:i})).reverse();
  const service=load('service/WeaknessService',{
    '../database/AppDatabase':{getPractices:async()=>[{createdTime:102,id:20,totalCount:0},...sessions]},
    '../model/Entities':load('model/Entities',{}),'../common/Utils':load('common/Utils',{})
  });
  const trend=await service.getOverallTrend();
  assert.deepEqual(trend.map(r=>r.rate),Array.from({length:10},(_,i)=>(i+2)/12));
});
