import { createRouter, createWebHistory } from "vue-router";
import HomeView from "@/views/HomeView.vue";
import MarketView from "@/views/MarketView.vue";
import HotRankView from "@/views/HotRankView.vue";
import StockView from "@/views/StockView.vue";
import FactorsView from "@/views/FactorsView.vue";
import SyncView from "@/views/SyncView.vue";
import SchedulerView from "@/views/SchedulerView.vue";
import StudioView from "@/views/StudioView.vue";
import VideoJobsView from "@/views/VideoJobsView.vue";
import VideoLibraryView from "@/views/VideoLibraryView.vue";
import LessonVideoView from "@/views/LessonVideoView.vue";
import LessonRenderView from "@/views/LessonRenderView.vue";
import LessonCartoonRenderView from "@/views/LessonCartoonRenderView.vue";
import BacktestView from "@/views/BacktestView.vue";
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
import SectorFundsView from "@/views/SectorFundsView.vue";
import SectorFundDeliverablesView from "@/views/SectorFundDeliverablesView.vue";
import SectorFundRenderView from "@/views/SectorFundRenderView.vue";
import StudyView from "@/views/StudyView.vue";
import DailyReviewView from "@/views/DailyReviewView.vue";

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
    { path: "/sector-funds", component: SectorFundsView },
    { path: "/sector-fund-deliverables", component: SectorFundDeliverablesView },
    { path: "/sync", component: SyncView },
    { path: "/scheduler", component: SchedulerView },
    { path: "/backtest", component: BacktestView },
    { path: "/study", component: StudyView },
    { path: "/daily-review", component: DailyReviewView },
    {
      path: "/video",
      component: StudioView,
      redirect: "/video/rank",
      children: [
        { path: "rank", component: RankMakerView },
        { path: "text", component: TextVideoView },
        { path: "inst", component: InstitutionView },
        { path: "stock", component: VideoMakerView },
        { path: "jobs", component: VideoJobsView },
        { path: "library", component: VideoLibraryView },
        { path: "lesson", component: LessonVideoView },
        { path: "lesson-render", component: LessonRenderView },
        { path: "lesson-cartoon-render", component: LessonCartoonRenderView },
      ],
    },
    { path: "/rank-video", component: RankVideoView },
    { path: "/text-render", component: TextRenderView },
    { path: "/inst-render", component: InstRenderView },
    { path: "/sectorfund-render", component: SectorFundRenderView },
    { path: "/rank", redirect: "/video/rank" },
    { path: "/text-video", redirect: "/video/text" },
    { path: "/institution", redirect: "/video/inst" },
  ],
});

export default router;
