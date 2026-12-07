import { useState } from "react";
import { Bar as RBar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmt } from "../api";
import { useApi } from "../hooks";
import { Card, Chip, Empty, ErrorBox, Loading, Page } from "../ui";

export default function WeeklyPage() {
  const [plan, setPlan] = useState<"marathon" | "ironman">("marathon");
  const { data, error } = useApi<any[]>(`/api/weekly?plan=${plan}`);
  const m = plan === "marathon";
  return (
    <Page title="Weekly summary" subtitle="Load ratio = this week ÷ your 4-week average. Over 1.3 is a big jump; over 1.5, cut back."
      actions={<div className="seg">
        <button className={m ? "on" : ""} onClick={() => setPlan("marathon")}>Marathon</button>
        <button className={!m ? "on" : ""} onClick={() => setPlan("ironman")}>Ironman</button>
      </div>}>
      <ErrorBox error={error} />
      {!data ? <Loading /> : data.length === 0 ? <Empty>No {plan} plan yet.</Empty> : (
        <>
          <Card title={m ? "Run miles: planned vs. logged" : "Hours: planned vs. logged"}>
            <div className="chart">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={data.map((w) => ({ week: w.week, Planned: m ? w.planned_run_mi : w.planned_hours, Logged: m ? w.run_mi : w.hours }))}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="week" tickLine={false} />
                  <YAxis width={36} tickLine={false} />
                  <Tooltip />
                  <Legend />
                  <RBar dataKey="Planned" fill="var(--planned)" radius={[4, 4, 0, 0]} />
                  <RBar dataKey="Logged" fill="var(--accent)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>Wk</th><th>Starts</th><th>Phase</th>
                  {m ? <><th className="num">Plan mi</th><th className="num">Run mi</th><th className="num">%</th><th className="num">Long (plan)</th></>
                    : <><th className="num">Plan hrs</th><th className="num">Hrs</th><th className="num">Swim yd</th><th className="num">Bike mi</th><th className="num">Run mi</th></>}
                  <th className="num">Change</th><th className="num">Load</th><th>Check</th><th className="num">Recovery</th><th className="num">HRV</th><th className="num">Sleep</th><th className="num">Legs</th></tr></thead>
                <tbody>
                  {data.map((w) => (
                    <tr key={w.week} className={w.current ? "today" : ""}>
                      <td>{w.week}</td><td className="nowrap">{fmt.date(w.start, { month: "short", day: "numeric" })}</td><td>{w.phase}</td>
                      {m ? <><td className="num">{fmt.num(w.planned_run_mi)}</td><td className="num">{fmt.num(w.run_mi)}</td>
                        <td className="num">{w.pct !== null ? `${Math.round(w.pct * 100)}%` : ""}</td>
                        <td className="num">{fmt.num(w.longest_run_mi)} ({fmt.num(w.planned_long_mi)})</td></>
                        : <><td className="num">{fmt.num(w.planned_hours)}</td><td className="num">{fmt.num(w.hours)}</td>
                          <td className="num">{w.swim_yd.toLocaleString()} / {w.planned_swim_yd.toLocaleString()}</td>
                          <td className="num">{fmt.num(w.bike_mi)}</td><td className="num">{fmt.num(w.run_mi)} / {fmt.num(w.planned_run_mi)}</td></>}
                      <td className="num">{w.change !== null ? `${w.change > 0 ? "+" : ""}${Math.round(w.change * 100)}%` : ""}</td>
                      <td className="num">{w.load_ratio ?? ""}</td>
                      <td><Chip text={w.load_check} /></td>
                      <td className="num">{w.avg_recovery !== null ? `${Math.round(w.avg_recovery)}%` : ""}</td>
                      <td className="num">{w.avg_hrv ?? ""}</td><td className="num">{w.avg_sleep_h ?? ""}</td><td className="num">{w.avg_legs ?? ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </Page>
  );
}
