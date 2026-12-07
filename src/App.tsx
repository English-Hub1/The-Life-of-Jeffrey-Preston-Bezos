import {useState} from 'react';
import {BookOpen, CheckCircle2, FileAudio, FileText, Film, Layers} from 'lucide-react';

interface AudiobookPart {
  part: number;
  title: string;
  wordCount: number;
  ttsWordCount: number;
  coverSrc: string;
  chapters: string[];
  summary: string;
}

const AUDIOBOOK_PARTS: AudiobookPart[] = [
  {
    part: 1,
    title: 'The Life of Jeffrey Preston Bezos Audiobook-part 1',
    wordCount: 28934,
    ttsWordCount: 28945,
    coverSrc: '/src/assets/images/audiobook_part_1_1796642933296.jpg',
    chapters: [
      'Part I: Origins and Early Curiosity',
      'Chapter 1: A Boy Born Into Uncertainty',
      "Chapter 2: The Grandfather's Ranch",
      'Chapter 3: A New Home in Houston',
      'Chapter 4: A Family Built Across Borders',
    ],
    summary:
      'From Albuquerque in 1964 and adoption by Cuban-born engineer Miguel "Mike" Bezos to summers repairing machinery in Cotulla, Texas, and elementary school in Houston.',
  },
  {
    part: 2,
    title: 'The Life of Jeffrey Preston Bezos Audiobook-part 2',
    wordCount: 28940,
    ttsWordCount: 28949,
    coverSrc: '/src/assets/images/audiobook_part_2_1796642934610.jpg',
    chapters: [
      'Chapter 5: A Curious Mind Takes Shape',
      'Part II: Ambition, Space, and Technical Foundations',
      'Chapter 6: From Houston to Florida',
      'Chapter 7: The Road to Miami Palmetto High',
      'Chapter 8: The Student Who Looked to Space',
      'Chapter 9: Princeton — Among the Brilliant',
    ],
    summary:
      'Radio Shack circuits, early Teletype programming, Miami Palmetto High, the Dream Institute, an orbital graduation vision, and electrical engineering and computer science at Princeton.',
  },
  {
    part: 3,
    title: 'The Life of Jeffrey Preston Bezos Audiobook-part 3',
    wordCount: 30969,
    ttsWordCount: 30978,
    coverSrc: '/src/assets/images/audiobook_part_3_1796642935311.jpg',
    chapters: [
      'Part III: Wall Street, the Internet, and the Birth of Amazon',
      'Chapter 10: The First Job — Fitel and the Global Network',
      'Chapter 11: Bankers Trust — Learning the Language of Finance',
      'Chapter 12: D. E. Shaw — A Different Kind of Wall Street',
      'Chapter 13: The Birth of Amazon — An Idea Becomes a Company',
    ],
    summary:
      'From Fitel and Bankers Trust to D. E. Shaw, spotting the rapid growth of the web in 1994, applying the regret-minimization framework, and launching Amazon out of a Bellevue garage.',
  },
  {
    part: 4,
    title: 'The Life of Jeffrey Preston Bezos Audiobook-part 4',
    wordCount: 30546,
    ttsWordCount: 30209,
    coverSrc: '/src/assets/images/audiobook_part_4_1796642935348.jpg',
    chapters: [
      'Chapter 14: Growing Beyond the Garage',
      'Chapter 15: Taking Amazon Public — The Risk Behind the Opportunity',
      'Chapter 16: The Race to Dominate Online Retail',
      'Part IV: The Everything Store, Prime, and the Cloud (Ch. 17–20)',
      'Part V: Blue Origin, Transition, and Legacy (Ch. 21–24)',
    ],
    summary:
      'The 1997 IPO, surviving the dot-com winter, Marketplace, Prime, AWS, Kindle, The Washington Post, Blue Origin above the Kármán line, CEO succession, and philanthropy.',
  },
];

const BOOK_PARTS = [
  'Part I: Origins and Early Curiosity (Chapters 1–5)',
  'Part II: Ambition, Space, and Technical Foundations (Chapters 6–9)',
  'Part III: Wall Street, the Internet, and the Birth of Amazon (Chapters 10–16)',
  'Part IV: The Everything Store, Prime, and the Cloud (Chapters 17–20)',
  'Part V: Blue Origin, Transition, and Legacy (Chapters 21–24)',
];

export default function App() {
  const [selectedPart, setSelectedPart] = useState<number>(1);
  const activePart = AUDIOBOOK_PARTS.find((p) => p.part === selectedPart) ?? AUDIOBOOK_PARTS[0];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <BookOpen className="h-6 w-6 text-amber-400" />
            <div>
              <h1 className="text-lg font-semibold tracking-wide text-white">
                The Life of Jeffrey Preston Bezos — Expanded Edition
              </h1>
              <p className="text-xs text-slate-400">By Walusimbi Leon</p>
            </div>
          </div>
          <div className="text-right text-xs text-slate-400">
            <p className="font-medium text-amber-300">119,314 Words · 5 Parts · 24 Chapters</p>
            <p>Kokoro TTS (af_heart · 0.85x · 128k)</p>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-10 px-6 py-10">
        <section className="grid gap-8 lg:grid-cols-[300px_1fr] lg:items-start">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900 shadow-2xl">
            <img
              src="/src/assets/images/marketing_cover_1796642934082.jpg"
              alt="The Life of Jeffrey Preston Bezos by Walusimbi Leon Marketing Cover"
              referrerPolicy="no-referrer"
              className="aspect-[3/4] w-full object-cover"
            />
            <div className="border-t border-slate-800 px-4 py-3 text-xs text-slate-400">
              Saved at <span className="font-mono text-slate-200">Marketing cover.jpg</span>
            </div>
          </div>

          <div className="space-y-6">
            <div>
              <p className="text-xs font-semibold uppercase tracking-widest text-amber-400">
                Complete Manuscript &amp; YouTube Audiobook Package
              </p>
              <h2 className="mt-2 text-3xl font-bold tracking-tight text-white">
                The Life of Jeffrey Preston Bezos
              </h2>
              <p className="mt-3 max-w-2xl text-sm leading-relaxed text-slate-300">
                Expanded across all original chapters with a clean rewrite of Chapter 5 and eight
                new chapters spanning Parts IV and V—covering the dot-com winter, Prime, AWS,
                Kindle, The Washington Post, Blue Origin, CEO succession, and philanthropy.
              </p>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <FileText className="h-4 w-4 text-amber-400" />
                  <span>Full Manuscript</span>
                </div>
                <p className="mt-2 text-2xl font-semibold text-white">119,314</p>
                <p className="text-xs text-slate-400">words in manuscript.txt</p>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <FileAudio className="h-4 w-4 text-cyan-400" />
                  <span>Audiobook Split</span>
                </div>
                <p className="mt-2 text-2xl font-semibold text-white">4 Parts</p>
                <p className="text-xs text-slate-400">~28.9k–30.9k words each</p>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <Film className="h-4 w-4 text-emerald-400" />
                  <span>Video Pipeline</span>
                </div>
                <p className="mt-2 text-2xl font-semibold text-white">af_heart</p>
                <p className="text-xs text-slate-400">Speed 0.85 · 128k MP3/AAC</p>
              </div>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-5">
              <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
                <Layers className="h-4 w-4 text-amber-400" />
                <span>Five-Part Structure</span>
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                {BOOK_PARTS.map((label) => (
                  <div key={label} className="flex items-center gap-2 text-xs text-slate-300">
                    <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                    <span>{label}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="text-xl font-semibold text-white">
                YouTube Audiobook Parts &amp; Static Cover Photos
              </h3>
              <p className="text-xs text-slate-400">
                Cleaned scripts in YouTube/Audiobooks/parts and 16:9 covers in
                YouTube/Audiobooks/Photoes
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {AUDIOBOOK_PARTS.map((part) => (
                <button
                  key={part.part}
                  type="button"
                  onClick={() => setSelectedPart(part.part)}
                  className={`rounded-lg border px-3.5 py-2 text-xs font-medium transition ${
                    selectedPart === part.part
                      ? 'border-amber-400 bg-amber-400/15 text-amber-300'
                      : 'border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700'
                  }`}
                >
                  Part {part.part}
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-6 rounded-xl border border-slate-800 bg-slate-900/60 p-6 lg:grid-cols-[1.2fr_1fr]">
            <div className="overflow-hidden rounded-lg border border-slate-800 bg-black">
              <img
                src={activePart.coverSrc}
                alt={activePart.title}
                referrerPolicy="no-referrer"
                className="aspect-video w-full object-cover"
              />
            </div>

            <div className="flex flex-col justify-between space-y-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between text-xs text-slate-400">
                  <span className="font-mono text-amber-300">{activePart.title}</span>
                  <span>{activePart.ttsWordCount.toLocaleString()} TTS words</span>
                </div>
                <p className="text-sm leading-relaxed text-slate-300">{activePart.summary}</p>
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Included Sections &amp; Chapters
                  </h4>
                  <ul className="space-y-1 text-xs text-slate-200">
                    {activePart.chapters.map((ch) => (
                      <li key={ch} className="flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-cyan-400" />
                        <span>{ch}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-400">
                <p>
                  Raw part:{' '}
                  <span className="font-mono text-slate-200">YouTube/{activePart.title}.txt</span>
                </p>
                <p className="mt-1">
                  TTS script:{' '}
                  <span className="font-mono text-slate-200">
                    YouTube/Audiobooks/parts/{activePart.title}.txt
                  </span>
                </p>
                <p className="mt-1">
                  Cover image:{' '}
                  <span className="font-mono text-slate-200">
                    YouTube/Audiobooks/Photoes/{activePart.title}.jpg
                  </span>
                </p>
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
