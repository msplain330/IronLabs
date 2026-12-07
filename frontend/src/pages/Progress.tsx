import { Bar, CartesianGrid, ComposedChart, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, BarChart } from "recharts";
import { fmt } from "../api";
import { useApi } from "../hooks";
import { Card, Empty, Loading, Page } from "../ui";

const COLORS = ["var(--sys-blue)", "var(--sys-orange)", "var(--sys-green)", "var(--sys-purple)", "var(--sys-red)", "var(--sys-teal)", "var(--sys-mint)", "var(--sys-pink)", "var(--sys-indigo)", "var(--sys-yellow)"];
const tick = (iso: string) => fmt.date(iso, { month: "short", day: "numeric" });

export default function ProgressPage() {
  const { data } = useApi<any>("/api/progress");
  if (!data) return <Page title="Progress"><Loading /></Page>;
  const exercises = Array.from(new Set(data.strength.flatMap((r: any) => Object.keys(r).filter((k) => k !== "date")))) as string[];
  return (
    <Page title="Progress" subtitle="Charts fill in as you log.">
      <div className="grid two">
        <Card title="Easy runs: pace and beats per mile" actions={<span className="muted small">lower = fitter</span>}>
          {data.easy_runs.length < 2 ? <Empty>Log a few easy runs (with heart rate) to see your aerobic fitness trend.</Empty> : (
            <div className="chart"><ResponsiveContainer width="100%" height={260}>
              <LineChart data={data.easy_runs}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={tick} minTickGap={24} />
                <YAxis yAxisId="p" width={40} reversed tickFormatter={(v) => fmt.pace(v)} domain={["dataMin - 0.5", "dataMax + 0.5"]} />
                <YAxis yAxisId="b" orientation="right" width={44} domain={["auto", "auto"]} />
                <Tooltip labelFormatter={tick} formatter={(v: any, n: any) => (n === "Pace" ? fmt.pace(v) : v)} />
                <Legend />
                <Line yAxisId="p" dataKey="pace" name="Pace" stroke="var(--accent)" dot={false} strokeWidth={2} connectNulls />
                <Line yAxisId="b" dataKey="beats_per_mile" name="Beats per mile" stroke="var(--sys-orange)" dot={false} strokeWidth={2} connectNulls />
              </LineChart>
            </ResponsiveContainer></div>
          )}
        </Card>
        <Card title="Long runs and races (mi)">
          {data.long_runs.length === 0 ? <Empty>No long runs logged yet.</Empty> : (
            <div className="chart"><ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.long_runs}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={tick} minTickGap={16} />
                <YAxis width={32} />
                <Tooltip labelFormatter={tick} />
                <Bar dataKey="miles" name="Miles" fill="var(--accent)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer></div>
          )}
        </Card>
        <Card title="Strength: heaviest weight per session (lb)">
          {data.strength.length === 0 ? <Empty>Save a strength workout with weights to start this chart.</Empty> : (
            <div className="chart"><ResponsiveContainer width="100%" height={280}>
              <LineChart data={data.strength}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={tick} minTickGap={24} />
                <YAxis width={36} />
                <Tooltip labelFormatter={tick} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {exercises.map((e, i) => <Line key={e} dataKey={e} stroke={COLORS[i % COLORS.length]} connectNulls dot strokeWidth={2} />)}
              </LineChart>
            </ResponsiveContainer></div>
          )}
        </Card>
        <Card title="WHOOP: HRV and resting HR (7-day averages)">
          {data.recovery.length < 2 ? <Empty>Connect WHOOP to see recovery trends.</Empty> : (
            <div className="chart"><ResponsiveContainer width="100%" height={260}>
              <LineChart data={data.recovery}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={tick} minTickGap={24} />
                <YAxis yAxisId="h" width={36} domain={["auto", "auto"]} />
                <YAxis yAxisId="r" orientation="right" width={36} domain={["auto", "auto"]} />
                <Tooltip labelFormatter={tick} />
                <Legend />
                <Line yAxisId="h" dataKey="hrv_7d" name="HRV (ms)" stroke="var(--sys-green)" dot={false} strokeWidth={2} connectNulls />
                <Line yAxisId="r" dataKey="rhr_7d" name="Resting HR" stroke="var(--sys-red)" dot={false} strokeWidth={2} connectNulls />
              </LineChart>
            </ResponsiveContainer></div>
          )}
        </Card>
        <Card title="WHOOP: recovery and day strain" className="span-two">
          {data.recovery.length < 2 ? <Empty>Connect WHOOP to see recovery and strain.</Empty> : (
            <div className="chart"><ResponsiveContainer width="100%" height={260}>
              <ComposedChart data={data.recovery}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickFormatter={tick} minTickGap={24} />
                <YAxis yAxisId="rec" width={36} domain={[0, 100]} />
                <YAxis yAxisId="s" orientation="right" width={30} domain={[0, 21]} />
                <Tooltip labelFormatter={tick} />
                <Legend />
                <Bar yAxisId="rec" dataKey="recovery" name="Recovery %" fill="var(--sys-green)" fillOpacity={0.55} radius={[3, 3, 0, 0]} />
                <Line yAxisId="s" dataKey="strain" name="Strain" stroke="var(--accent)" dot={false} strokeWidth={2} connectNulls />
              </ComposedChart>
            </ResponsiveContainer></div>
          )}
        </Card>
      </div>
    </Page>
  );
}
