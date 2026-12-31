// Chọn màn theo đường dẫn: trang đầu hoặc một dự án.
import { Header } from "./components/Header";
import { NotFound } from "./components/NotFound";
import { match, usePath } from "./router";
import ProjectScreen from "./screens/ProjectScreen";
import StartScreen from "./screens/start/StartScreen";

export default function App() {
  const path = usePath();
  let params;
  if (match("/", path)) {
    return (
      <>
        <Header path={path} />
        <StartScreen />
      </>
    );
  }
  // cùng một DuAnMan (cùng key) cho mọi thẻ của dự án: đổi thẻ không mở lại kết nối hay tải lại hình 3D
  if ((params = match("/du-an/:ma", path) ?? match("/du-an/:ma/:the", path)))
    return <ProjectScreen key={params.ma} projectId={params.ma} tabParam={params.the} />;
  return (
    <>
      <Header path={path} />
      <NotFound />
    </>
  );
}
