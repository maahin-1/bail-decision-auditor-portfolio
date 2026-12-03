import { Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { Overview } from "./views/Overview";
import { ReliabilityView } from "./views/Reliability";
import { RegionsView, RegionPage } from "./views/Regions";
import { GroupsView, GroupPage } from "./views/Groups";
import { LookupView } from "./views/Lookup";
import { ExternalView } from "./views/External";
import { LargerView } from "./views/Larger";
import { OrdersView } from "./views/Orders";
import { SimilarView } from "./views/Similar";
import { MethodView } from "./views/Method";
import { CaseStudyView } from "./views/CaseStudy";
import { ExperimentsView } from "./views/Experiments";
import { NotFound } from "./views/NotFound";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Overview />} />
        <Route path="reliability" element={<ReliabilityView />} />
        <Route path="regions" element={<RegionsView />} />
        <Route path="regions/:slug" element={<RegionPage />} />
        <Route path="groups" element={<GroupsView />} />
        <Route path="groups/:slug" element={<GroupPage />} />
        <Route path="lookup" element={<LookupView />} />
        <Route path="external" element={<ExternalView />} />
        <Route path="larger" element={<LargerView />} />
        <Route path="similar" element={<SimilarView />} />
        <Route path="orders" element={<OrdersView />} />
        <Route path="method" element={<MethodView />} />
        <Route path="case-study" element={<CaseStudyView />} />
        <Route path="experiments" element={<ExperimentsView />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
