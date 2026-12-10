import { ChatPane } from "@/components/ChatPane";
import { Header } from "@/components/Header";
import { IngestModal } from "@/components/IngestModal";
import { InspectorPane } from "@/components/InspectorPane";

export default function HomePage() {
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-canvas text-ink">
      <Header />

      <main className="min-h-0 flex-1 p-3 sm:p-4">
        <div className="grid h-full min-h-0 grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="min-h-0 lg:col-span-7">
            <ChatPane />
          </div>
          <div className="min-h-0 lg:col-span-5">
            <InspectorPane />
          </div>
        </div>
      </main>

      <IngestModal />
    </div>
  );
}
