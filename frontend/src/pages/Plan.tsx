import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { fmt } from "../api";
import { useApi } from "../hooks";
import { Card, Chip, Empty, ErrorBox, Loading, Page } from "../ui";

type PDay = { id: number; date: string; week: number; phase: string; session: string; run_miles: number; swim_yd: number;
  bike_min: number; details: string; strength: string; focus: string; logged: string; status: string };

export default function PlanPage() {
  const [plan, setPlan] = useState<"marathon" | "ironman">("marathon");
  const { data, error } = useApi<{ days: PDay[]; today: string }>(`/api/plan?plan=${plan}`);
  const todayRef = useRef<HTMLTableRowElement>(null);
  const weeks = useMemo(() => {
    const m = new Map<number, PDay[]>();
    data?.days.forEach((d) => m.set(d.week, [...(m.get(d.week) ?? []), d]));
    return [...m.entries()];
  }, [data]);
  useEffect(() => { todayRef.current?.scrollIntoView({ block: "center" }); }, [data]);

  return (
    <Page title="Training plan" actions={
      <div className="seg">
        <button className={plan === "marathon" ? "on" : ""} onClick={() => setPlan("marathon")}>Marathon</button>
        <button className={plan === "ironman" ? "on" : ""} onClick={() => setPlan("ironman")}>Ironman</button>
      </div>}>
      <ErrorBox error={error} />
      {!data ? <Loading /> : data.days.length === 0 ? (
        <Empty>No {plan} plan yet. Add your race date in <Link to="/settings">Settings</Link>.</Empty>
      ) : weeks.map(([w, days]) => {
        const miles = days.reduce((s, d) => s + d.run_miles, 0);
        const swim = days.reduce((s, d) => s + d.swim_yd, 0);
        const bike = days.reduce((s, d) => s + d.bike_min, 0);
        const focus = days.find((d) => d.focus)?.focus;
        return (
          <Card key={w} title={`Week ${w} · ${days[0].phase}`} actions={
            <span className="muted small">{fmt.date(days[0].date, { month: "short", day: "numeric" })} · {plan === "marathon"
              ? `${fmt.num(miles)} mi` : `${swim.toLocaleString()} yd swim · ${fmt.minutes(bike)} bike · ${fmt.num(miles)} mi run`}</span>}>
            {focus && <p className="focus">{focus}</p>}
            <div className="table-wrap">
              <table className="table plan">
                <tbody>
                  {days.map((d) => {
                    const isToday = d.date === data.today;
                    return (
                      <tr key={d.id} ref={isToday ? todayRef : undefined}
                        className={`${isToday ? "today" : ""} ${d.session === "Rest" || d.details === "Rest" ? "rest" : ""} ${/Long|RACE|MARATHON|Tune-up/.test(d.session) ? "key" : ""}`}>
                        <td className="nowrap">{fmt.date(d.date)}</td>
                        <td className="nowrap"><strong>{d.session}</strong>{d.run_miles > 0 && plan === "marathon" && <span className="pill">{fmt.num(d.run_miles)} mi</span>}</td>
                        <td>{d.details}{d.strength && <div className="muted small">Strength: {d.strength}</div>}</td>
                        <td className="nowrap muted small">{d.logged}</td>
                        <td><Chip text={d.status} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        );
      })}
    </Page>
  );
}
