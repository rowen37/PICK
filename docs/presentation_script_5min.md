# PICK Slide-by-Slide Presentation Script (Original `Part A.docx` Wording, Aligned to `PICK.pptx` Slides 1–8)

**Deck**: `PICK.pptx` (8 slides, strictly forward — zero backtracking)  
**Policy**: Preserves the original wording and conversational tone of `Part A.docx` verbatim, only re-sliced 1-to-1 per slide with minimal cuts.

---

## Part A — English Presentation Script (1 Paragraph per Slide)

### Slide 1 — `PICK: PICK a point, PICK up your parcel` *(0:00 – 0:10)*
I handled the spatial data and statistical models for PICK.

### Slide 2 — `Home delivery VS Pick-up station ?` *(0:10 – 0:35)*
Our idea started with a simple everyday contrast. In China, neighborhood parcel pickup stations are everywhere—small packages for a community usually get dropped at 1 central spot, and people pick them up on their way home. In the US, almost everything still goes straight to your front door.

### Slide 3 — `Cut down last-mile delivery trips · lower carbon emissions · cut driver labor` *(0:35 – 1:15)*
We wondered: if we consolidate small deliveries into a few local pickup points, we can cut down last-mile delivery trips, lower carbon emissions, and cut driver workload, making local logistics cleaner and more efficient. While looking into this, I noticed Vinted—a popular secondhand fashion marketplace—is rolling out Vinted Go in the US with delivery partner SpeedX, turning local shops into parcel pickup points. So we used University City, a dense and walkable neighborhood, as our testbed to see how well this kind of network currently serves local residents.

### Slide 4 — `Population Placement: Census Blocks vs. Real Buildings` *(1:15 – 1:40)* `[fig1]`
To measure that fairly, we built a realistic base map from public data. We placed residents onto actual residential buildings based on living space, while keeping student dorms in their own blocks—since dorms already have their own mailrooms.

### Slide 5 — `Study Area Foundation: Walk Network & Real Pickup Sites` *(1:40 – 2:15)* `[fig2]`
Then we layered on real walkable streets and sidewalks from OpenStreetMap. Building new pickup facilities from scratch is expensive, so the practical approach is partnering with existing neighborhood shops—like convenience stores, supermarkets, and pharmacies. We found 68 active local shops in and around University City as our candidate pool. Right now, Vinted Go grows mainly through voluntary merchant sign-ups, which is why its 17 active locations tend to cluster along the main commercial strip or sit outside the neighborhood.

### Slide 6 — `Routing Validation & Real-World Detours` *(2:15 – 2:40)* `[fig3]`
When measuring walking distance, we snap homes and shops directly onto the street network. That matters here because railway tracks and bridges block direct paths—on average, walking takes about 1.3x longer than a straight line, so simple radius circles miss the real picture.

### Slide 7 — `Siting Performance vs. Observed Network` *(2:40 – 3:35)* `[fig4]`
Instead of treating Vinted Go's setup as a flaw, we use its current 17-point network as a real-world benchmark—to see how much further this pickup-point model can scale if we place those 17 spots closer to where residents actually walk. Looking at a 5-minute walk—about 400 meters—Vinted Go reaches about 25% of residents, picking 17 shops at random averages around 40%, and optimizing for walking distance jumps coverage to roughly 75%—and nearly 100% within 10 minutes. Even strictly inside University City, comparing 7 local points against 7 model-picked shops, coverage roughly doubles. We also checked how many spots the area actually needs before gains level off: around 10 to 12 well-placed shops already cover over 60% within 5 minutes, and these results stay consistent across different random runs.

### Slide 8 — `Observed vs. Walking-Optimized Siting` *(3:35 – 4:15)* `[fig5]`
On the map, none of the 17 model-picked shops overlap with Vinted's current points, filling in the residential blocks to the north and south. Overall, University City already has the local shops needed to grow a strong pickup network—partnering with the right ones near residential areas can roughly triple 5-minute walking access, creating a win-win-win for shoppers, carriers, and the environment. Next, my teammate will dive deeper into evaluating how the current network performs and break down the cost side of running this model. Thank you!

---

## Part B — 中文逐页对应版（沿用原稿语气，一页一段）

### Slide 1 — 封面 *(0:00 – 0:10)*
大家好，我负责的是 PICK 项目的空间底图、步行算路和选址模型。

### Slide 2 — `Home delivery VS Pick-up station ?` *(0:10 – 0:35)*
我们的想法源于一个很日常的对比。在国内，小区门口到处都有自提点，几栋楼的小包裹集中送到 1 个点，大家顺路取走就行；但在美国，几乎所有快递还是直接送到家门口。

### Slide 3 — 三个收益与 Vinted Go 切入点 *(0:35 – 1:15)*
我们就在想：如果把小件包裹集中到几个社区自提点，就能减少最后一公里的派送车程、降低碳排放，同时节省配送人力成本，让末端物流更环保、更高效。顺着这个思路，我注意到二手服饰交易平台 Vinted 正在美国联合末端配送商 SpeedX 铺设 Vinted Go 自提网络，把街边小店变成快递自提点。于是我们以人口密集、步行需求高的大学城为研究范围，想看看这种自提网络目前对本地居民的覆盖情况到底怎么样。

### Slide 4 — `Population Placement`（`fig1`）*(1:15 – 1:40)*
为了算得贴近现实，我们用公开数据搭了底图：按居住面积把居民落到具体的住宅楼上，同时把学生宿舍单独留在宿舍街区——因为宿舍本身有自己的收发室，不需要混进周围的普通民宅里。

### Slide 5 — `Study Area Foundation`（`fig2`）*(1:40 – 2:15)*
接着，我们把 OpenStreetMap 里真实连通的步行道和人行道也叠了上去。如果要落地，从头新建自提点成本太高了，最现实的方式就是跟街区里现成的日常商铺合作，比如便利店、超市和药店。我们在大学城及周边一共整理出 68 家在营商铺作为候选池。目前 Vinted Go 主要是靠商铺自主报名签约发展起来的，所以它现有的 17 个活跃点大多集中在中间商业街或者界外。

### Slide 6 — `Routing Validation & Real-World Detours`（`fig3`）*(2:15 – 2:40)*
算步行距离时，我们把住户和商铺直接贴到对应的路段上。在这边用真实路网很关键，因为铁路线和桥梁会阻断直线通行——全区走下来，实际步行平均要比直线多出 1.3 倍左右，直接画直线圆圈是算不准的。

### Slide 7 — `Siting Performance vs. Observed Network`（`fig4`）*(2:40 – 3:35)*
我们不是去否定现状，而是把 Vinted 现有的这 17 个点作为一个现实参照基准，看看在同样 17 家店的规模下，如果按“更贴近居民步行动线”的思路去布局，能覆盖得多全面。按 5 分钟步行（大约 400 米）来看，Vinted Go 现状大概覆盖 25% 的居民，随机抽 17 家店平均也能到 40% 左右，而一旦按步行距离优化布局，覆盖率就能提升到 75% 左右——10 分钟步行更是接近 100%。就算只看大学城界内，拿 7 个界内点跟模型选出的 7 家店比，覆盖率也能翻 2 倍。从曲线上看，5 分钟步行到 10 到 12 家店时增长就开始放缓、覆盖率已超过 60%，而且换不同随机起点结果都很稳。

### Slide 8 — `Observed vs. Walking-Optimized Siting`（`fig5`）*(3:35 – 4:15)*
看这张地图对比：模型选出来的 17 家店和现有 Vinted 点一家都不重合，正好把南北两片居民区的空白补上了。总的来说，大学城本身就有足够的现成商铺来支撑起一个好用的自提网络——只要选对贴近居民区的合作店铺，就能让 5 分钟步行覆盖翻将近 3 倍，让购物者、快递方和城市环境三方受益。接下来，我的队友会进一步对现状网络的表现做更深入的评估，并为大家拆解这套模式背后的成本核算。谢谢大家！
