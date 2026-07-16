"use client";

import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronRight,
  CircleHelp,
  ExternalLink,
  FilePenLine,
  BookOpenText,
  ImagePlus,
  LoaderCircle,
  Maximize2,
  RotateCcw,
  Ruler,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { ChangeEvent, DragEvent, useEffect, useMemo, useRef, useState } from "react";
import { analyzeImages, confirmCustomRepeat, confirmRegion, createDraft, createReconstructionGuide, reanalyzeFreeformRegion, saveFreeformRegion } from "@/lib/api";
import { demoAnalysis } from "@/lib/demo";
import type { FitInputs, GarmentAnalysis, PatternDraft, ReconstructionGuide, StitchRegion } from "@/lib/types";

type Step = "upload" | "analysis" | "guide" | "fit" | "draft";

const steps: Array<{ id: Step; label: string }> = [
  { id: "upload", label: "Add photo" },
  { id: "analysis", label: "Review stitches" },
  { id: "guide", label: "Reconstruction guide" },
  { id: "fit", label: "Set your fit" },
  { id: "draft", label: "Edit draft" },
];

const progressCopy = [
  ["Reading the silhouette", "Separating garment structure from the background"],
  ["Finding stitch regions", "Looking for repeats, ridges, clusters, and joins"],
  ["Ranking techniques", "Comparing visible evidence with US stitch terminology"],
  ["Checking what we know", "Marking uncertainty before generating any counts"],
];

const defaultFit: FitInputs = {
  stitches: 16,
  rows: 12,
  swatchSize: 4,
  bust: 38,
  length: 22,
  sleeveLength: 18,
  armholeDepth: 8,
  ease: 4,
  hook: 5,
  yarnWeight: "Worsted / Medium (4)",
};

function Logo() {
  return (
    <div className="brand" aria-label="Loopwise home">
      <span className="brand-mark"><span /></span>
      <span>loopwise</span>
    </div>
  );
}

function Confidence({ value }: { value: number }) {
  const tone = value >= 0.7 ? "high" : value >= 0.45 ? "medium" : "low";
  return <span className={`confidence ${tone}`}>{Math.round(value * 100)}% match</span>;
}

function StepRail({ current }: { current: Step }) {
  const index = steps.findIndex((item) => item.id === current);
  return (
    <ol className="step-rail" aria-label="Pattern creation progress">
      {steps.map((item, itemIndex) => (
        <li key={item.id} className={itemIndex === index ? "active" : itemIndex < index ? "complete" : ""}>
          <span className="step-dot">{itemIndex < index ? <Check size={13} strokeWidth={3} /> : itemIndex + 1}</span>
          <span>{item.label}</span>
          {itemIndex < steps.length - 1 && <i />}
        </li>
      ))}
    </ol>
  );
}

function UploadScreen({ onFiles, onDemo }: { onFiles: (files: File[]) => void; onDemo: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const handle = (files: FileList | null) => {
    const selected = Array.from(files ?? []).filter((file) => file.type.startsWith("image/")).slice(0, 5);
    if (selected.length) onFiles(selected);
  };
  return (
    <main className="upload-page">
      <section className="hero-copy">
        <p className="eyebrow"><Sparkles size={14} /> Crochet, decoded</p>
        <h1>From inspiration<br />to <em>your</em> pattern.</h1>
        <p className="hero-lede">Upload a crochet piece you love. We’ll help identify the stitches, understand its construction, and shape an editable pattern around your measurements and gauge.</p>
        <div className="trust-row">
          <span><ScanSearch size={18} /> Evidence-backed stitch matching</span>
          <span><Ruler size={18} /> Calculated from your real gauge</span>
          <span><ShieldCheck size={18} /> Uncertainty stays visible</span>
        </div>
      </section>
      <section className="upload-card-wrap">
        <div className="thread thread-one" />
        <div className="thread thread-two" />
        <div
          className={`upload-card ${dragging ? "dragging" : ""}`}
          onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event: DragEvent) => { event.preventDefault(); setDragging(false); handle(event.dataTransfer.files); }}
        >
          <div className="upload-icon"><ImagePlus size={30} /></div>
          <h2>Start with clear photos</h2>
          <p>Add a front garment view plus closeups of stitches, seams, neckline, or shaping. Up to five originals can support one analysis.</p>
          <button className="primary-button" onClick={() => input.current?.click()}><Upload size={17} /> Choose 1–5 photos</button>
          <button className="secondary-button demo-start-button" onClick={onDemo}><BookOpenText size={16} /> Try the guided demo</button>
          <input ref={input} type="file" multiple accept="image/jpeg,image/png,image/webp" hidden onChange={(event) => handle(event.target.files)} />
          <span className="drop-copy">or drag & drop · JPG, PNG, WEBP · 15 MB each</span>
        </div>
        <p className="privacy-note"><ShieldCheck size={13} /> Your photo is used only for this project.</p>
      </section>
    </main>
  );
}

function Analyzing({ src, stage }: { src: string; stage: number }) {
  return (
    <main className="analyzing-page">
      <section className="analysis-image-shell">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt="Uploaded crochet piece" />
        <div className="scan-line" />
        <div className="scan-grid" />
      </section>
      <section className="analysis-progress">
        <p className="eyebrow"><Sparkles size={14} /> Looking closely</p>
        <h1>Unraveling the details</h1>
        <p>We keep observations, inferences, and unknowns separate.</p>
        <div className="progress-list">
          {progressCopy.map(([title, subtitle], index) => (
            <div key={title} className={index < stage ? "done" : index === stage ? "working" : "waiting"}>
              <span>{index < stage ? <Check size={16} /> : index === stage ? <LoaderCircle className="spin" size={18} /> : index + 1}</span>
              <div><strong>{title}</strong><small>{subtitle}</small></div>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}

function RegionImage({ src, region, zoomed = false }: { src: string; region: StitchRegion; zoomed?: boolean }) {
  const { x, y, width, height } = region.box;
  if (zoomed) {
    return (
      <div className="crop-image">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt={`Close view of ${region.label}`} style={{ width: `${100 / width}%`, height: `${100 / height}%`, left: `${-x * 100 / width}%`, top: `${-y * 100 / height}%` }} />
      </div>
    );
  }
  return (
    <div className="evidence-image">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={src} alt="Uploaded crochet piece with stitch evidence" />
      <span className="evidence-box" style={{ left: `${x * 100}%`, top: `${y * 100}%`, width: `${width * 100}%`, height: `${height * 100}%` }}>
        <i>{region.label}</i>
      </span>
    </div>
  );
}

function AnalysisScreen({ sources, analysis, isDemo, onAnalysis, onDemoRecheck, onGuide, generatingGuide, onContinue, onRestart }: {
  sources: Record<string, string>;
  analysis: GarmentAnalysis;
  isDemo: boolean;
  onAnalysis: (analysis: GarmentAnalysis) => void;
  onDemoRecheck: (regionIndex: number, description: string) => Promise<GarmentAnalysis>;
  onGuide: () => void;
  generatingGuide: boolean;
  onContinue: () => void;
  onRestart: () => void;
}) {
  const [activeId, setActiveId] = useState(analysis.regions[0]?.id);
  const [customEditing, setCustomEditing] = useState(false);
  const [customText, setCustomText] = useState(analysis.regions[0]?.customDescription ?? "");
  const [customError, setCustomError] = useState("");
  const [customSaving, setCustomSaving] = useState(false);
  const [rechecking, setRechecking] = useState(false);
  const [repeatSaving, setRepeatSaving] = useState(false);
  const active = analysis.regions.find((region) => region.id === activeId) ?? analysis.regions[0];
  const [viewedSourceId, setViewedSourceId] = useState(active?.sourceImageId ?? analysis.sourceImages[0]?.id);
  const activeSrc = (active?.sourceImageId && sources[active.sourceImageId]) || Object.values(sources)[0] || "";
  const viewedSrc = (viewedSourceId && sources[viewedSourceId]) || activeSrc;
  const mappedCount = analysis.regions.filter((region) => region.confirmedId || region.confirmedCustomRepeat).length;
  const reviewedCount = analysis.regions.filter((region) => region.confirmedId || region.customDescription).length;
  const confirm = (regionId: string, stitchId: string) => {
    onAnalysis({ ...analysis, regions: analysis.regions.map((region) => region.id === regionId ? { ...region, confirmedId: stitchId, customDescription: undefined, customInterpretation: undefined, confirmedCustomRepeat: undefined } : region) });
    setCustomEditing(false);
    setCustomText("");
    void confirmRegion(analysis.projectId, regionId, stitchId);
  };
  const selectRegion = (regionId: string) => {
    const region = analysis.regions.find((item) => item.id === regionId);
    setActiveId(regionId);
    setViewedSourceId(region?.sourceImageId ?? viewedSourceId);
    setCustomText(region?.customDescription ?? "");
    setCustomEditing(Boolean(region?.customDescription));
    setCustomError("");
  };
  const saveCustom = async () => {
    if (!active || !customText.trim()) return;
    const description = customText.trim();
    setCustomSaving(true);
    setCustomError("");
    try {
      await saveFreeformRegion(analysis.projectId, active.id, description);
      onAnalysis({ ...analysis, regions: analysis.regions.map((region) => region.id === active.id ? { ...region, confirmedId: undefined, customDescription: description, customInterpretation: undefined, confirmedCustomRepeat: undefined } : region) });
      setCustomEditing(false);
    } catch {
      setCustomError("Could not save the correction. Check that the local API is running and try again.");
    } finally {
      setCustomSaving(false);
    }
  };
  const recheckCustom = async () => {
    if (!active?.customDescription) return;
    setRechecking(true);
    setCustomError("");
    try {
      const activeIndex = Math.max(0, analysis.regions.findIndex((region) => region.id === active.id));
      const updated = isDemo
        ? await onDemoRecheck(activeIndex, active.customDescription)
        : await reanalyzeFreeformRegion(analysis.projectId, active.id, active.customDescription);
      onAnalysis(updated);
      setActiveId(updated.regions[activeIndex]?.id ?? updated.regions[0]?.id);
    } catch {
      setCustomError("Could not compare the description with the image. Check the local Codex proxy and API, then try again.");
    } finally {
      setRechecking(false);
    }
  };
  const chooseCustomRepeat = async (repeatMultiple: number) => {
    if (!active) return;
    setRepeatSaving(true);
    setCustomError("");
    try {
      const updated = await confirmCustomRepeat(analysis.projectId, active.id, repeatMultiple);
      onAnalysis(updated);
      setActiveId(active.id);
    } catch {
      setCustomError("Could not confirm that repeat. Choose one of the proposed spans or re-check the image.");
    } finally {
      setRepeatSaving(false);
    }
  };
  return (
    <main className="studio-page">
      <div className="studio-heading">
        <div>
          <button className="text-button" onClick={onRestart}><ArrowLeft size={15} /> New photo</button>
          <h1>Here’s what we can see.</h1>
          <p>Review each highlighted area. Your confirmation keeps the pattern grounded in the photo.</p>
        </div>
        <div className="status-stack">
          {isDemo && <span className="demo-pill">Local demo · Codex unavailable</span>}
          <span className={`tier-pill ${analysis.capabilityTier}`}><CheckCircle2 size={15} /> {analysis.capabilityTier === "pattern_ready" ? "Calculated sizing available" : "Reconstruction guide available"}</span>
        </div>
      </div>
      <section className="analysis-summary">
        <div><span>Object</span><strong>{analysis.category}</strong></div>
        <div><span>Likely construction</span><strong>{analysis.construction}</strong></div>
        <div><span>Overall confidence</span><strong>{Math.round(analysis.confidence * 100)}%</strong></div>
        <div><span>Visible regions</span><strong>{analysis.regions.length}</strong></div>
      </section>
      <div className="analysis-grid">
        <section className="evidence-panel">
          {analysis.sourceImages.length > 1 && <div className="source-image-strip" aria-label="Original evidence photos">{analysis.sourceImages.map((image, index) => <button key={image.id} className={viewedSourceId === image.id ? "active" : ""} onClick={() => setViewedSourceId(image.id)}><span>{index + 1}</span><strong>{image.role.replaceAll("_", " ")}</strong><small>{image.filename}</small></button>)}</div>}
          {active && viewedSourceId === active.sourceImageId ? <RegionImage src={viewedSrc} region={active} /> : <div className="evidence-image">{/* eslint-disable-next-line @next/next/no-img-element */}<img src={viewedSrc} alt="Selected original evidence photo" /></div>}
          <div className="image-caption"><ScanSearch size={15} /> Evidence is taken from your original image only <Maximize2 size={15} /></div>
        </section>
        <section className="review-panel">
          <div className="review-header">
            <div><p className="eyebrow">Stitch regions</p><h2>{mappedCount} of {analysis.regions.length} mapped</h2></div>
            <div className="mini-progress"><i style={{ width: `${(mappedCount / analysis.regions.length) * 100}%` }} /></div>
          </div>
          <div className="region-tabs" role="tablist">
            {analysis.regions.map((region, index) => (
              <button key={region.id} className={region.id === activeId ? "active" : ""} onClick={() => selectRegion(region.id)}>
                {region.confirmedId || region.confirmedCustomRepeat ? <CheckCircle2 size={16} /> : <span>{index + 1}</span>}{region.label}
              </button>
            ))}
          </div>
          {active && <div className="region-detail">
            <RegionImage src={activeSrc} region={active} zoomed />
            {active.visibleCues.length > 0 && <div className="visible-cues"><strong>Visible cues</strong>{active.visibleCues.map((cue) => <span key={cue}>{cue}</span>)}</div>}
            <div className="evidence-note"><CircleHelp size={15} /><p><strong>What we noticed</strong>{active.evidence}</p></div>
            <h3>Which stitch looks right?</h3>
            <div className="candidate-list">
              {active.candidates.slice(0, 3).map((candidate, index) => (
                <button key={candidate.id} className={active.confirmedId === candidate.id ? "selected" : ""} onClick={() => confirm(active.id, candidate.id)}>
                  <span className="radio">{active.confirmedId === candidate.id && <span />}</span>
                  <div><strong>{candidate.name}</strong><small>{index === 0 ? "Best visual match" : index === 2 ? "Lower-confidence alternative" : "Possible alternative"}</small></div>
                  <Confidence value={candidate.confidence} />
                  {(candidate.evidenceFor.length > 0 || candidate.missingEvidence.length > 0) && <div className="candidate-evidence"><span>{candidate.evidenceFor.join(" · ")}</span>{candidate.missingEvidence.length > 0 && <small>Still needed: {candidate.missingEvidence.join(" · ")}</small>}</div>}
                </button>
              ))}
            </div>
            {!customEditing && <button className="custom-stitch-toggle" onClick={() => { setCustomText(active.customDescription ?? ""); setCustomEditing(true); }}>None of these — describe the stitch</button>}
            {customEditing && <div className="custom-stitch-entry">
              <label htmlFor={`custom-${active.id}`}>What does it look like?</label>
              <textarea id={`custom-${active.id}`} value={customText} maxLength={200} rows={3} placeholder="Example: linked shells with a raised post between repeats" onChange={(event) => setCustomText(event.target.value)} />
              {customError && <p className="custom-stitch-error">{customError}</p>}
              <div><span>{customText.length}/200</span><button className="primary-button" disabled={!customText.trim() || customSaving} onClick={() => void saveCustom()}>{customSaving ? "Saving…" : "Save correction"}</button></div>
            </div>}
            {active.customDescription && !customEditing && <div className="custom-stitch-saved">
              <strong>Your description</strong>
              <span>{active.customDescription}</span>
              <small>Codex treats this as a hypothesis and compares it with the highlighted area in your original photo.</small>
              <button className="secondary-button custom-recheck-button" disabled={rechecking} onClick={() => void recheckCustom()}>{rechecking ? <><LoaderCircle className="spin" size={15} /> Re-checking image…</> : <><ScanSearch size={15} /> {isDemo ? "Connect Codex & re-check" : "Re-check image + description"}</>}</button>
              {isDemo && <small>This will re-analyze your original photo with Codex, then compare your description.</small>}
            </div>}
            {active.customInterpretation && !customEditing && <div className="custom-interpretation">
              <div className="interpretation-heading">
                <div><span className={`alignment-pill ${active.customInterpretation.imageAlignment}`}>{active.customInterpretation.imageAlignment.replaceAll("_", " ")}</span><span className="assessment-confidence">{Math.round(active.customInterpretation.confidence * 100)}% assessment confidence</span></div>
                <strong>Codex image comparison</strong>
              </div>
              <p>{active.customInterpretation.evidence}</p>
              <div className="normalized-recipe"><span>Normalized US recipe</span><strong>{active.customInterpretation.normalizedRecipe || "Could not normalize from the visible evidence."}</strong></div>
              {active.customInterpretation.repeatOptions.length > 0 && <div className="repeat-options">
                <span>How many foundation stitches does one repeat consume?</span>
                {active.customInterpretation.repeatOptions.map((option) => <button key={option.repeatMultiple} className={active.confirmedCustomRepeat === option.repeatMultiple ? "selected" : ""} disabled={repeatSaving || !["supported", "plausible"].includes(active.customInterpretation!.imageAlignment)} onClick={() => void chooseCustomRepeat(option.repeatMultiple)}><strong>{option.repeatMultiple} stitch{option.repeatMultiple === 1 ? "" : "es"}</strong><small>{option.explanation}</small>{active.confirmedCustomRepeat === option.repeatMultiple && <CheckCircle2 size={16} />}</button>)}
              </div>}
              {!["supported", "plausible"].includes(active.customInterpretation.imageAlignment) && <small className="interpretation-blocked">The photo does not support this description strongly enough to use it for counts. Revise the description or choose a canonical candidate.</small>}
            </div>}
            {customError && !customEditing && <p className="custom-stitch-error standalone">{customError}</p>}
            {active.candidates.find((candidate) => candidate.id === active.confirmedId)?.tutorialUrl && (
              <a className="tutorial-link" target="_blank" rel="noreferrer" href={active.candidates.find((candidate) => candidate.id === active.confirmedId)?.tutorialUrl}><span><strong>{active.candidates.find((candidate) => candidate.id === active.confirmedId)?.tutorialTitle ?? "Learn this technique"}</strong><small>{active.candidates.find((candidate) => candidate.id === active.confirmedId)?.tutorialCreator}{active.candidates.find((candidate) => candidate.id === active.confirmedId)?.tutorialTimestamp !== undefined ? ` · starts at ${Math.floor((active.candidates.find((candidate) => candidate.id === active.confirmedId)?.tutorialTimestamp ?? 0) / 60)}:${String((active.candidates.find((candidate) => candidate.id === active.confirmedId)?.tutorialTimestamp ?? 0) % 60).padStart(2, "0")}` : ""}</small></span><ExternalLink size={14} /></a>
            )}
          </div>}
        </section>
      </div>
      <div className="action-bar">
        <div><strong>{mappedCount ? "Build from what the photo supports" : "Start with a cautious visual reconstruction"}</strong><span>A reconstruction guide is always available. Exact gauge-adjusted counts require confirmed stitches and a validated construction.</span></div>
        <div className="action-buttons">
          <button className="primary-button" disabled={generatingGuide} onClick={onGuide}>{generatingGuide ? <><LoaderCircle className="spin" size={17} /> Writing guide…</> : <><BookOpenText size={17} /> Build reconstruction guide</>}</button>
          <button className="secondary-button" disabled={reviewedCount !== analysis.regions.length} onClick={onContinue}>Set measurements <ArrowRight size={17} /></button>
        </div>
      </div>
    </main>
  );
}

function NumberField({ label, value, onChange, suffix, min = 0.1, step = 0.5, hint }: { label: string; value: number; onChange: (value: number) => void; suffix: string; min?: number; step?: number; hint?: string }) {
  return <label className="field"><span>{label}</span><div><input type="number" value={value} min={min} step={step} onChange={(event) => onChange(Number(event.target.value))} /><i>{suffix}</i></div>{hint && <small>{hint}</small>}</label>;
}

function FitScreen({ analysis, values, onValues, onBack, onGuide, generatingGuide, onGenerate, generating }: {
  analysis: GarmentAnalysis;
  values: FitInputs;
  onValues: (value: FitInputs) => void;
  onBack: () => void;
  onGuide: () => void;
  generatingGuide: boolean;
  onGenerate: () => void;
  generating: boolean;
}) {
  const finishedBust = values.bust + values.ease;
  const unresolvedCustomCount = analysis.regions.filter((region) => region.customDescription && !region.confirmedCustomRepeat).length;
  const hasUnmappedStitches = analysis.regions.some((region) => !region.confirmedId && !region.confirmedCustomRepeat);
  const update = (key: keyof FitInputs, value: number | string) => onValues({ ...values, [key]: value });
  return (
    <main className="fit-page">
      <div className="page-title"><button className="text-button" onClick={onBack}><ArrowLeft size={15} /> Stitch review</button><p className="eyebrow"><Ruler size={14} /> Fit calculator</p><h1>Make it fit <em>you.</em></h1><p>Materials suggest a starting point. Your measured swatch is what makes the math reliable.</p></div>
      {analysis.capabilityTier === "analysis_only" && <div className="capability-warning"><AlertTriangle size={19} /><div><strong>Exact counts are not validated for this construction yet.</strong><span>You can still build a detailed visual reconstruction guide with close-ups, likely stitch recipes, working direction, alternatives, and clearly marked uncertainty.</span></div></div>}
      {unresolvedCustomCount > 0 && <div className="capability-warning"><AlertTriangle size={19} /><div><strong>{unresolvedCustomCount} free-form stitch description{unresolvedCustomCount > 1 ? "s need" : " needs"} image review.</strong><span>Your measurements stay here, but return to stitch review, compare the description with the photo, and confirm a repeat span before building the draft.</span></div></div>}
      <div className="fit-grid">
        <section className="form-card">
          <div className="form-section">
            <div className="section-number">1</div><div className="section-title"><h2>Your gauge swatch</h2><p>Count across the center of a washed, blocked swatch.</p></div>
            <div className="field-row"><NumberField label="Stitches" value={values.stitches} onChange={(v) => update("stitches", v)} suffix="sts" /><NumberField label="Rows" value={values.rows} onChange={(v) => update("rows", v)} suffix="rows" /><NumberField label="Measured over" value={values.swatchSize} onChange={(v) => update("swatchSize", v)} suffix="in" /></div>
          </div>
          <div className="form-section">
            <div className="section-number">2</div><div className="section-title"><h2>Body & desired fit</h2><p>Measure your body, not another garment.</p></div>
            <div className="field-row"><NumberField label="Full bust" value={values.bust} onChange={(v) => update("bust", v)} suffix="in" /><NumberField label="Desired ease" value={values.ease} onChange={(v) => update("ease", v)} suffix="in" hint="Positive = a roomier fit" /><NumberField label="Body length" value={values.length} onChange={(v) => update("length", v)} suffix="in" /></div>
            <div className="field-row two"><NumberField label="Sleeve length" value={values.sleeveLength} onChange={(v) => update("sleeveLength", v)} suffix="in" /><NumberField label="Armhole depth" value={values.armholeDepth} onChange={(v) => update("armholeDepth", v)} suffix="in" /></div>
          </div>
          <div className="form-section last">
            <div className="section-number">3</div><div className="section-title"><h2>Materials</h2><p>These are documented in your pattern, not used to guess gauge.</p></div>
            <div className="field-row two"><label className="field"><span>Yarn weight</span><div><select value={values.yarnWeight} onChange={(e) => update("yarnWeight", e.target.value)}><option>DK / Light (3)</option><option>Worsted / Medium (4)</option><option>Bulky (5)</option><option>Super bulky (6)</option></select></div></label><NumberField label="Hook size" value={values.hook} onChange={(v) => update("hook", v)} suffix="mm" /></div>
          </div>
        </section>
        <aside className="fit-summary">
          <p className="eyebrow">Live fit preview</p><h2>Your pullover</h2>
          <div className="sweater-shape"><span className="sleeve left" /><span className="body-shape"><i /></span><span className="sleeve right" /></div>
          <div className="fit-stat hero-stat"><span>Finished bust</span><strong>{finishedBust.toFixed(1)}<small> in</small></strong><p>{values.ease >= 0 ? "+" : ""}{values.ease} in ease from your body</p></div>
          <div className="fit-stat-grid"><div><span>Stitch gauge</span><strong>{(values.stitches / values.swatchSize).toFixed(1)} <small>sts/in</small></strong></div><div><span>Row gauge</span><strong>{(values.rows / values.swatchSize).toFixed(1)} <small>rows/in</small></strong></div></div>
          <div className="math-note"><ShieldCheck size={16} /><span>All counts will be rounded to preserve the stitch repeat, with each adjustment explained.</span></div>
          {analysis.capabilityTier === "analysis_only" ? (
            <button className="primary-button full" onClick={onGuide} disabled={generatingGuide}>{generatingGuide ? <><LoaderCircle className="spin" size={17} /> Writing guide…</> : <><BookOpenText size={17} /> Build reconstruction guide</>}</button>
          ) : (
            <button className="primary-button full" onClick={onGenerate} disabled={generating || hasUnmappedStitches}>{generating ? <><LoaderCircle className="spin" size={17} /> Calculating pattern…</> : hasUnmappedStitches ? <>Review stitch repeat to build draft</> : <>Build calculated pattern <Sparkles size={17} /></>}</button>
          )}
        </aside>
      </div>
    </main>
  );
}

function GuideScreen({ guide, analysis, sources, isDemo, onGuide, onBack, onFit, onRestart }: {
  guide: ReconstructionGuide;
  analysis: GarmentAnalysis;
  sources: Record<string, string>;
  isDemo: boolean;
  onGuide: (guide: ReconstructionGuide) => void;
  onBack: () => void;
  onFit: () => void;
  onRestart: () => void;
}) {
  const updateSection = (index: number, body: string) => onGuide({ ...guide, sections: guide.sections.map((section, sectionIndex) => sectionIndex === index ? { ...section, body } : section), revision: guide.revision + 1 });
  return (
    <main className="draft-page guide-page">
      <div className="draft-title">
        <div><button className="text-button" onClick={onBack}><ArrowLeft size={15} /> Stitch review</button><p className="eyebrow"><BookOpenText size={14} /> Editable reconstruction guide · revision {guide.revision}</p><h1>{guide.title}</h1><p>{guide.summary}</p></div>
        <div className="draft-actions"><button className="secondary-button" onClick={onRestart}><RotateCcw size={16} /> Start over</button>{analysis.capabilityTier === "pattern_ready" && <button className="primary-button" onClick={onFit}>Add calculated sizing <Ruler size={16} /></button>}<span className="validation-review"><ScanSearch size={16} /> Evidence guide</span></div>
      </div>
      {isDemo && <div className="demo-banner"><Sparkles size={17} /><span><strong>Local fallback guide</strong> — connect the Codex proxy for a deeper visual reconstruction.</span></div>}
      <section className="guide-mode-note"><ShieldCheck size={18} /><div><strong>Useful even without validated construction math</strong><span>This guide can suggest stitches, direction, and assembly checkpoints. It deliberately uses measurements and swatches instead of invented garment counts.</span></div></section>
      <div className="guide-facts"><div><span>Construction hypothesis</span><strong>{guide.constructionHypothesis}</strong></div><div><span>Probable working direction</span><strong>{guide.workingDirection}</strong></div><div><span>Original evidence</span><strong>{analysis.sourceImages.length} photo{analysis.sourceImages.length === 1 ? "" : "s"}</strong></div></div>
      <section className="guide-closeups" aria-label="Evidence close-ups">
        <div className="guide-section-heading"><p className="eyebrow">Close-up evidence</p><h2>What each region may be showing</h2><p>Each crop comes from an original upload. Compare it with your swatch before committing to the full garment.</p></div>
        <div className="guide-closeup-grid">{guide.regionGuides.map((item) => {
          const region = analysis.regions.find((candidate) => candidate.id === item.regionId);
          const src = (item.sourceImageId && sources[item.sourceImageId]) || Object.values(sources)[0] || "";
          return <article className="guide-closeup-card" key={item.regionId}>{region && src ? <RegionImage src={src} region={region} zoomed /> : <div className="crop-image empty">Close-up unavailable</div>}<div><span className="confidence medium">{Math.round(item.confidence * 100)}% assessment</span><h3>{item.label}</h3><p>{item.observation}</p><strong>{item.stitchInterpretation}</strong>{item.alternatives.length > 0 && <small>Also compare: {item.alternatives.join(" · ")}</small>}</div></article>;
        })}</div>
      </section>
      <div className="draft-grid guide-draft-grid">
        <article className="pattern-paper">
          {guide.sections.map((section, index) => <section className="editable-section" key={`${section.title}-${index}`}><div><span>{String(index + 1).padStart(2, "0")}</span><h2>{section.title}</h2><i>Editable</i></div><textarea aria-label={`${section.title} guide`} value={section.body} rows={Math.max(4, section.body.split("\n").length + 1)} onChange={(event) => updateSection(index, event.target.value)} /></section>)}
          <p className="pattern-footnote">This is an original, best-effort reconstruction guide—not a recovered designer pattern. Unseen details remain unresolved.</p>
        </article>
        <aside className="draft-sidebar">
          <section className="warning-card"><h2><AlertTriangle size={18} /> What remains uncertain</h2><ul>{[...guide.uncertainties, ...guide.verificationWarnings].map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul></section>
          <section className="provenance-card"><p className="eyebrow">Guide provenance</p><h2>Grounded in your photos</h2><ul><li><Check size={14} /> {guide.regionGuides.length} original-image region{guide.regionGuides.length === 1 ? "" : "s"}</li><li><Check size={14} /> No authoritative garment counts</li><li><Check size={14} /> Analyst {analysis.modelVersion} · {analysis.reasoningEffort}</li><li><Check size={14} /> Verifier {guide.verifierModel}</li></ul></section>
          <section className="tutorial-card"><p className="eyebrow">Technique library</p><h2>Try the matched techniques</h2>{guide.tutorials.length ? guide.tutorials.map((tutorial) => <a key={tutorial.id} href={tutorial.url} target="_blank" rel="noreferrer"><span><strong>{tutorial.title}</strong><small>{tutorial.publisher}{tutorial.timestamp !== undefined ? ` · ${Math.floor(tutorial.timestamp / 60)}:${String(tutorial.timestamp % 60).padStart(2, "0")}` : ""}</small></span><ChevronRight size={16} /></a>) : <p>No allowlisted tutorial matched yet.</p>}</section>
        </aside>
      </div>
    </main>
  );
}

function DraftScreen({ draft, analysis, isDemo, onDraft, onBack, onRestart }: { draft: PatternDraft; analysis: GarmentAnalysis; isDemo: boolean; onDraft: (draft: PatternDraft) => void; onBack: () => void; onRestart: () => void }) {
  const updateSection = (index: number, body: string) => onDraft({ ...draft, sections: draft.sections.map((section, sectionIndex) => sectionIndex === index ? { ...section, body } : section), revision: draft.revision + 1 });
  const tutorials = analysis.regions.flatMap((region) => region.candidates.filter((candidate) => candidate.id === region.confirmedId && candidate.tutorialUrl));
  return (
    <main className="draft-page">
      <div className="draft-title"><div><button className="text-button" onClick={onBack}><ArrowLeft size={15} /> Measurements</button><p className="eyebrow"><FilePenLine size={14} /> Editable draft · revision {draft.revision}</p><h1>{draft.title}</h1><p>{draft.summary}</p></div><div className="draft-actions"><button className="secondary-button" onClick={onRestart}><RotateCcw size={16} /> Start over</button><span className={draft.valid ? "validation-pass" : "validation-review"}>{draft.valid ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}{draft.valid ? "Math checks passed" : "Review needed"}</span></div></div>
      {isDemo && <div className="demo-banner"><Sparkles size={17} /><span><strong>Demo draft</strong> — local Codex analysis was unavailable, so these counts were calculated safely in your browser.</span></div>}
      <div className="draft-grid">
        <article className="pattern-paper">
          <section className="pattern-overview"><div><span>Finished bust</span><strong>{draft.finishedBust.toFixed(1)} in</strong></div><div><span>Panel width</span><strong>{(draft.finishedBust / 2).toFixed(1)} in</strong></div><div><span>Foundation count</span><strong>{draft.panelStitches} sts</strong></div><div><span>Body length</span><strong>{draft.bodyRows} rows</strong></div></section>
          <section className="materials"><h2>Materials</h2><ul>{draft.materials.map((material) => <li key={material}>{material}</li>)}</ul></section>
          {draft.sections.map((section, index) => <section className="editable-section" key={section.title}><div><span>{String(index + 1).padStart(2, "0")}</span><h2>{section.title}</h2><i>Editable</i></div><textarea aria-label={`${section.title} instructions`} value={section.body} rows={4} onChange={(event) => updateSection(index, event.target.value)} /></section>)}
          <p className="pattern-footnote">This is an original draft based on visible evidence and your measurements. Make a gauge swatch and check fit as you work.</p>
        </article>
        <aside className="draft-sidebar">
          <section className={draft.warnings.length || draft.verificationWarnings?.length ? "warning-card" : "success-card"}><h2>{draft.warnings.length || draft.verificationWarnings?.length ? <AlertTriangle size={18} /> : <CheckCircle2 size={18} />}{draft.warnings.length || draft.verificationWarnings?.length ? "Things to review" : "Ready to make"}</h2>{draft.warnings.length || draft.verificationWarnings?.length ? <ul>{[...draft.warnings, ...(draft.verificationWarnings ?? [])].map((warning) => <li key={warning}>{warning}</li>)}</ul> : <p>All evidence and deterministic math checks pass.</p>}</section>
          <section className="provenance-card"><p className="eyebrow">Pattern provenance</p><h2>Built from visible evidence</h2><ul><li><Check size={14} /> {analysis.regions.filter((region) => region.confirmedId || region.confirmedCustomRepeat).length} confirmed stitch regions</li><li><Check size={14} /> {analysis.sourceImages.length} original photo{analysis.sourceImages.length === 1 ? "" : "s"} used as evidence</li><li><Check size={14} /> Gauge-based stitch & row counts</li><li><Check size={14} /> Analyst {analysis.modelVersion} · {analysis.reasoningEffort}</li><li><Check size={14} /> Verifier {draft.verifierModel ?? "deterministic"}</li></ul></section>
          <section className="tutorial-card"><p className="eyebrow">Technique library</p><h2>Tutorials for your pattern</h2>{tutorials.length ? tutorials.map((tutorial) => <a key={tutorial.id} href={tutorial.tutorialUrl} target="_blank" rel="noreferrer"><span><strong>{tutorial.tutorialTitle ?? tutorial.name}</strong><small>{tutorial.tutorialCreator}</small></span><ChevronRight size={16} /></a>) : <p>Confirm a stitch with a matched tutorial to see it here.</p>}</section>
        </aside>
      </div>
    </main>
  );
}

export default function Home() {
  const [step, setStep] = useState<Step>("upload");
  const [files, setFiles] = useState<File[]>([]);
  const [sources, setSources] = useState<Record<string, string>>({});
  const [analysis, setAnalysis] = useState<GarmentAnalysis>();
  const [guide, setGuide] = useState<ReconstructionGuide>();
  const [draft, setDraft] = useState<PatternDraft>();
  const [fit, setFit] = useState(defaultFit);
  const [analyzing, setAnalyzing] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generatingGuide, setGeneratingGuide] = useState(false);
  const [progress, setProgress] = useState(0);
  const [isDemo, setIsDemo] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const sourceUrlsRef = useRef<string[]>([]);

  useEffect(() => () => { sourceUrlsRef.current.forEach((url) => URL.revokeObjectURL(url)); window.clearInterval(timer.current); }, []);
  const currentStep = useMemo(() => analyzing ? "upload" : step, [analyzing, step]);

  const selectFiles = async (nextFiles: File[]) => {
    Object.values(sources).forEach((url) => URL.revokeObjectURL(url));
    const localUrls = nextFiles.map((file) => URL.createObjectURL(file));
    sourceUrlsRef.current = localUrls;
    setFiles(nextFiles); setSources({ pending: localUrls[0] }); setAnalyzing(true); setProgress(0); setAnalysis(undefined); setGuide(undefined); setDraft(undefined);
    timer.current = window.setInterval(() => setProgress((value) => Math.min(3, value + 1)), 900);
    const result = await analyzeImages(nextFiles);
    window.clearInterval(timer.current);
    setProgress(4);
    await new Promise((resolve) => window.setTimeout(resolve, 250));
    setSources(Object.fromEntries(result.analysis.sourceImages.map((image, index) => [image.id, localUrls[index] ?? localUrls[0]])));
    setAnalysis(result.analysis); setIsDemo(result.isDemo); setAnalyzing(false); setStep("analysis");
  };
  const startDemo = () => {
    const demo = structuredClone(demoAnalysis);
    setAnalysis(demo); setGuide(undefined); setDraft(undefined); setSources({ "demo-source": "/demo-swatch.svg" }); setIsDemo(true); setStep("analysis");
  };
  const restart = () => { sourceUrlsRef.current.forEach((url) => URL.revokeObjectURL(url)); sourceUrlsRef.current = []; setStep("upload"); setFiles([]); setSources({}); setAnalysis(undefined); setGuide(undefined); setDraft(undefined); setIsDemo(false); };
  const generateGuide = async () => {
    if (!analysis) return;
    setGeneratingGuide(true);
    const result = await createReconstructionGuide(analysis);
    setGuide(result.guide); setIsDemo(result.isDemo); setGeneratingGuide(false); setStep("guide");
  };
  const generate = async () => {
    if (!analysis) return;
    setGenerating(true);
    const result = await createDraft(analysis, fit);
    setDraft(result.draft); setIsDemo(result.isDemo); setGenerating(false); setStep("draft");
  };
  const recheckDemo = async (regionIndex: number, description: string) => {
    if (!files.length) throw new Error("The original photos are no longer available.");
    const result = await analyzeImages(files);
    if (result.isDemo) throw new Error("Codex analysis is still unavailable.");
    const target = result.analysis.regions[regionIndex] ?? result.analysis.regions[0];
    if (!target) throw new Error("Codex did not identify a stitch region to re-check.");
    await saveFreeformRegion(result.analysis.projectId, target.id, description);
    const updated = await reanalyzeFreeformRegion(result.analysis.projectId, target.id, description);
    const localUrls = Object.values(sources);
    setSources(Object.fromEntries(updated.sourceImages.map((image, index) => [image.id, localUrls[index] ?? localUrls[0]])));
    setIsDemo(false);
    return updated;
  };

  return (
    <div className="app-shell">
      <header className="topbar"><Logo /><StepRail current={currentStep} /><a className="help-link" href="mailto:help@loopwise.local"><CircleHelp size={16} /> Help</a></header>
      {analyzing && Object.values(sources)[0] ? <Analyzing src={Object.values(sources)[0]} stage={progress} /> : step === "upload" ? <UploadScreen onFiles={selectFiles} onDemo={startDemo} /> : step === "analysis" && analysis ? <AnalysisScreen sources={sources} analysis={analysis} isDemo={isDemo} onAnalysis={setAnalysis} onDemoRecheck={recheckDemo} onGuide={generateGuide} generatingGuide={generatingGuide} onContinue={() => setStep("fit")} onRestart={restart} /> : step === "guide" && analysis && guide ? <GuideScreen guide={guide} analysis={analysis} sources={sources} isDemo={isDemo} onGuide={setGuide} onBack={() => setStep("analysis")} onFit={() => setStep("fit")} onRestart={restart} /> : step === "fit" && analysis ? <FitScreen analysis={analysis} values={fit} onValues={setFit} onBack={() => setStep(guide ? "guide" : "analysis")} onGuide={generateGuide} generatingGuide={generatingGuide} onGenerate={generate} generating={generating} /> : step === "draft" && analysis && draft ? <DraftScreen draft={draft} analysis={analysis} isDemo={isDemo} onDraft={setDraft} onBack={() => setStep("fit")} onRestart={restart} /> : <UploadScreen onFiles={selectFiles} onDemo={startDemo} />}
      <footer><Logo /><span>Patterns shaped by evidence, gauge, and you.</span><span>Built thoughtfully for makers.</span></footer>
    </div>
  );
}
