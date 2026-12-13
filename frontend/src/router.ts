import { createRouter, createWebHistory } from "vue-router";
import HomeView from "@/views/HomeView.vue";
import MarketView from "@/views/MarketView.vue";
import HotRankView from "@/views/HotRankView.vue";
import StockView from "@/views/StockView.vue";
import FactorsView from "@/views/FactorsView.vue";
import SyncView from "@/views/SyncView.vue";
import SchedulerView from "@/views/SchedulerView.vue";
import VideoMakerView from "@/views/VideoMakerView.vue";
import RankMakerView from "@/views/RankMakerView.vue";
import RankVideoView from "@/views/RankVideoView.vue";
import TextVideoView from "@/views/TextVideoView.vue";
import TextRenderView from "@/views/TextRenderView.vue";
import InstitutionView from "@/views/InstitutionView.vue";
import InstRenderView from "@/views/InstRenderView.vue";
import UsSectorsView from "@/views/UsSectorsView.vue";
import UsConceptsView from "@/views/UsConceptsView.vue";
import QdiiView from "@/views/QdiiView.vue";
import HuaweiChainView from "@/views/HuaweiChainView.vue";
import NewHighView from "@/views/NewHighView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", component: HomeView },
    { path: "/market", component: MarketView },
    { path: "/hot-rank", component: HotRankView },
    { path: "/stock/:symbol", component: StockView, props: true },
    { path: "/factors", component: FactorsView },
    { path: "/us-sectors", component: UsSectorsView },
    { path: "/us-concepts", component: UsConceptsView },
    { path: "/qdii", component: QdiiView },
    { path: "/huawei", component: HuaweiChainView },
    { path: "/new-highs", component: NewHighView },
    { path: "/sync", component: SyncView },
    { path: "/scheduler", component: SchedulerView },
    { path: "/video", component: VideoMakerView },
    { path: "/rank-video", component: RankVideoView },
    { path: "/rank", component: RankMakerView },
    { path: "/text-video", component: TextVideoView },
    { path: "/text-render", component: TextRenderView },
    { path: "/institution", component: InstitutionView },
    { path: "/inst-render", component: InstRenderView },
  ],
});

export default router;
