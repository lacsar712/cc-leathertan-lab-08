# 皮革鞣制台 · cc-leathertan-lab

其他垂类 · 皮革鞣制台（从零新建，禁同皮换骨）。

- 端口：**14600**
- 栈：litestar
- 导航壳：left / 主题 tanbark
- 主链：生皮点收 → 浸灰脱毛 → 软化浸酸 → 鞣制转鼓 → 中和复鞣 → 染色加脂 → 干燥定型 → 出厂鞣制签
- 登录：`dispatcher` / `leathertan`；`observer` / `leathertan`
- 禁同骨：轧染色牢度/硫变仪/层压抽真空/奶酪盐渍/渥堆翻堆/宝石切向/钟表游丝
- 15 切口：`题库/leathertan_15切口规划_20261206.md`

## LT08 · 缺裁证三红（三裁边签发门闩）

出厂鞣制签须写满三裁边（铬滴定摘要边 / 浸酸封口令边 / 干燥含水裁边）方可成正式证；
缺一格即不进外发集合，签章徽、物流挂靠、客商核验号一律不亮。

- 三裁边同事务写满 → 外发集合；缺一格 / 草稿证不得冒充正式（`certs_svc`）
- 干燥挂靠灯仅「三裁齐套 + 正式」为绿（`dries_svc.truck_dock_light`）
- 鞣革总闸 certs 检查遇缺裁即红灯（`tan_gate.snapshot`）
- 齐套抬证：甲=缺边整笔撤销；乙=影子草稿 + 旁路账册物化证匣意图，主签章零改；
  齐套后物流改绑三裁齐套读引用；空匣意图只读历史轨；禁正式与影子匣并读；同卷争用只留一笔

```bash
PYTHONPATH=backend python3 -m pytest tests/test_lt08_draftcert_a.py \
  tests/test_lt08_truckdock_b.py tests/test_lt08_certlift.py -q
```

```powershell
cd claude-workspace/scripts
python _smoke_lab_access.py --dir ..\cc-leathertan-lab --keep-up
```
