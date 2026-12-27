import { Link } from 'react-router-dom'
import { useRef, useState, useEffect } from 'react'
import {
  MessageSquare,
  BookOpen,
  Brain,
  Zap,
  ArrowRight,
  ChevronRight,
  Network,
  ClipboardCheck,
  Code2,
  Database,
  Bot,
  Eye,
  Search,
  Trophy,
  BarChart3,
  Camera,
  Sun,
  Moon,
} from 'lucide-react'
import { useStore } from '../store/useStore'
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useGSAP } from '@gsap/react'
import Lenis from 'lenis'

gsap.registerPlugin(ScrollTrigger)

/* ========== Data ========== */
const courses = [
  { title: 'Python 编程基础', desc: '从零掌握 Python 语法、数据类型与函数定义', icon: Code2, level: '入门' },
  { title: '数据结构与算法', desc: '链表、树、图等核心数据结构与经典算法', icon: Database, level: '基础' },
  { title: 'AI 入门基础', desc: '人工智能发展历程、基本概念与核心思想', icon: Brain, level: '入门' },
  { title: '机器学习', desc: '监督学习、无监督学习与模型评估方法', icon: Bot, level: '中级' },
  { title: '深度学习', desc: '神经网络、CNN、RNN 与 Transformer 架构', icon: Network, level: '中级' },
  { title: '自然语言处理', desc: '文本处理、词嵌入、大语言模型原理与应用', icon: MessageSquare, level: '进阶' },
  { title: '计算机视觉', desc: '图像分类、目标检测与图像生成技术', icon: Eye, level: '进阶' },
  { title: '推荐与搜索系统', desc: '协同过滤、内容推荐与搜索引擎核心原理', icon: Search, level: '进阶' },
]

const examFeatures = [
  { icon: ClipboardCheck, title: '多题型覆盖', desc: '单选、判断、简答三种题型，全面检验知识掌握程度' },
  { icon: Camera, title: '坐姿检测', desc: '考试全程 AI 监测坐姿，培养良好的学习习惯' },
  { icon: BarChart3, title: '综合评分', desc: '考试成绩与坐姿分数加权计算，给出客观的综合评价' },
  { icon: Trophy, title: '能力画像', desc: '按维度生成雷达图，直观展示各知识点的掌握情况' },
]

const aiTutorFeatures = [
  { icon: MessageSquare, title: '即时答疑', desc: '遇到不理解的概念，直接提问即可获得清晰的解释' },
  { icon: Brain, title: '个性化指导', desc: '根据你的学习画像，提供针对性的知识讲解和学习建议' },
  { icon: BookOpen, title: '课程伴学', desc: '结合课程内容进行深入讲解，帮你吃透每个知识点' },
  { icon: Zap, title: '考前复习', desc: '快速梳理重点难点，生成针对性的复习要点和练习' },
]

const steps = [
  { icon: BookOpen, title: '初稿生成', desc: '基于 8 维画像与多领域混合检索切片，按难度与风格生成个性化资源初稿' },
  { icon: Brain, title: '并行双维质疑', desc: '事实核查与学情审查并发执行，逐句比对知识库出处锁定潜在风险点' },
  { icon: ClipboardCheck, title: '局部补丁与硬规则放行', desc: '仅输出句子级替换补丁，Python 确定性校验放行，端到端真实耗时 12~18s' },
]

/* ========== Components ========== */
function NavBar() {
  const [scrolled, setScrolled] = useState(false)
  const { darkMode, toggleDarkMode } = useStore()

  useEffect(() => {
    const sentinel = document.createElement('div')
    sentinel.style.position = 'absolute'
    sentinel.style.top = '20px'
    sentinel.style.height = '1px'
    sentinel.style.width = '1px'
    sentinel.style.pointerEvents = 'none'
    document.body.prepend(sentinel)
    const obs = new IntersectionObserver(
      ([e]) => setScrolled(!e.isIntersecting),
      { threshold: 0 }
    )
    obs.observe(sentinel)
    return () => { obs.disconnect(); sentinel.remove() }
  }, [])

  return (
    <nav className={`navbar ${scrolled ? 'scrolled' : ''}`}>
      <div className="max-w-[1080px] mx-auto flex items-center justify-between px-6 h-16">
        <Link to="/" className="flex items-center gap-2.5 no-underline">
          <div className="w-7 h-7 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-primary)' }}>
            <Zap size={14} className="text-white" />
          </div>
          <span className="text-[15px] font-semibold" style={{ color: 'var(--color-text)' }}>智学星球</span>
        </Link>
        <div className="flex items-center gap-2">
          <button
            onClick={toggleDarkMode}
            className="btn-ghost-nav"
            title={darkMode ? '切换到浅色模式' : '切换到深色模式'}
          >
            {darkMode ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <Link to="/arena" className="btn-ghost-nav">双画像实验室</Link>
          <Link to="/login" className="btn-ghost-nav">登录</Link>
          <Link to="/login" className="btn-primary" style={{ padding: '8px 20px', fontSize: '14px' }}>开始学习</Link>
        </div>
      </div>
    </nav>
  )
}

/* ========== Hooks ========== */
// Feature 列表项入场（AI Tutor / Exam 共用）— §4.2
function useFeatureStagger(ref: React.RefObject<HTMLElement>, scope: React.RefObject<HTMLElement>) {
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!ref.current) return
    const items = ref.current.querySelectorAll('.feature-item')
    if (items.length === 0) return
    gsap.set(items, { opacity: 0, y: 20, filter: 'blur(5px)' })
    gsap.to(items, {
      opacity: 1,
      y: 0,
      filter: 'blur(0px)',
      duration: 0.55,
      ease: 'expo.out',
      stagger: 0.07,
      scrollTrigger: {
        trigger: ref.current,
        start: 'top 75%',
        once: true,
      },
      clearProps: 'all',  // 清除内联 style，否则 .card-hoverable:hover 的 transform 不会生效
    })
  }, { scope })
}

/* ========== Page ========== */
export default function HomePage() {
  const containerRef = useRef<HTMLDivElement>(null)
  const heroTitleRef = useRef<HTMLHeadingElement>(null)
  const heroSubRef = useRef<HTMLParagraphElement>(null)
  const heroDescRef = useRef<HTMLParagraphElement>(null)
  const heroBtnsRef = useRef<HTMLDivElement>(null)
  const heroVisualRef = useRef<HTMLDivElement>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const scoreRef = useRef<HTMLDivElement>(null)
  const heroSectionRef = useRef<HTMLElement>(null)
  const heroHintRef = useRef<HTMLDivElement>(null)
  const timelineSectionRef = useRef<HTMLElement>(null)
  const aiTutorFeaturesRef = useRef<HTMLDivElement>(null)
  const examFeaturesRef = useRef<HTMLDivElement>(null)

  // Lenis 惯性平滑滚动（苹果官网式手感），仅在落地页启用，离开即销毁。
  // 与 ScrollTrigger 联动：lenis 滚动事件驱动 ScrollTrigger.update，
  // rAF 走 gsap.ticker 保证与所有补间同一时钟。prefers-reduced-motion 时不启用。
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const lenis = new Lenis({
      duration: 1.15,
      easing: (t: number) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
    })
    lenis.on('scroll', ScrollTrigger.update)
    const tick = (time: number) => lenis.raf(time * 1000)
    gsap.ticker.add(tick)
    gsap.ticker.lagSmoothing(0)
    return () => {
      gsap.ticker.remove(tick)
      lenis.destroy()
      // 恢复 GSAP 默认的 lagSmoothing，否则其他页面所有 GSAP 动画的卡顿平滑策略都会受影响
      gsap.ticker.lagSmoothing(500, 33)
    }
  }, [])

  // Hero entrance animation
  // 用 fromTo 显式声明 from/to，避免 from 在某些 React 18 + GSAP lazy 组合下
  // 只 set 起始值不写结束值（实测 h1 在某些条件下 stuck at opacity:0, y:40）。
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const tl = gsap.timeline({ defaults: { ease: 'expo.out' } })
    tl.fromTo(heroTitleRef.current, { y: 40, opacity: 0, filter: 'blur(12px)' }, { y: 0, opacity: 1, filter: 'blur(0px)', duration: 1.1 })
      .fromTo(heroSubRef.current, { y: 30, opacity: 0, filter: 'blur(8px)' }, { y: 0, opacity: 1, filter: 'blur(0px)', duration: 0.9 }, '-=0.7')
      .fromTo(heroDescRef.current, { y: 25, opacity: 0, filter: 'blur(6px)' }, { y: 0, opacity: 1, filter: 'blur(0px)', duration: 0.9 }, '-=0.6')
      .fromTo(heroBtnsRef.current, { y: 20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.8 }, '-=0.55')
      .fromTo(heroVisualRef.current, { y: 50, opacity: 0, scale: 0.92 }, { y: 0, opacity: 1, scale: 1, duration: 1.2 }, '-=0.8')
      .fromTo(heroHintRef.current, { opacity: 0 }, { opacity: 1, duration: 0.8 }, '-=0.3')
  }, { scope: containerRef })

  // SVG orbiting animation (infinite)
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!svgRef.current) return
    const q = gsap.utils.selector(svgRef.current)
    // Dashed ring slow rotation
    gsap.to(q('.ring-dashed'), { rotation: 360, duration: 60, repeat: -1, ease: 'none', transformOrigin: '50% 50%' })
    // Accent arc counter-rotation
    gsap.to(q('.ring-arc'), { rotation: -360, duration: 45, repeat: -1, ease: 'none', transformOrigin: '50% 50%' })
    // Satellite nodes gentle float
    gsap.to(q('.sat-1'), { y: -8, duration: 3, repeat: -1, yoyo: true, ease: 'sine.inOut' })
    gsap.to(q('.sat-2'), { y: 6, x: -4, duration: 3.5, repeat: -1, yoyo: true, ease: 'sine.inOut', delay: 0.5 })
    gsap.to(q('.sat-3'), { y: -5, x: 5, duration: 4, repeat: -1, yoyo: true, ease: 'sine.inOut', delay: 1 })
    // Central node pulse
    gsap.to(q('.center-glow'), { scale: 1.08, opacity: 0.7, duration: 2.5, repeat: -1, yoyo: true, ease: 'sine.inOut', transformOrigin: '50% 50%' })
  }, { scope: svgRef })

  // How it works — pin scroll narrative (标题模糊聚焦 → 卡片逐个浮入 → 连线生长) — §2.2 场景 3
  // 连线动画合并进 pin 时间线：独立 ScrollTrigger 在 pin 偏移下位置会算错。
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const section = timelineSectionRef.current
    if (!section) return
    const cards = section.querySelectorAll('.step-card')
    const header = section.querySelector('.steps-header')
    const connectors = section.querySelectorAll('.connector-line')
    if (cards.length === 0) return
    gsap.set(cards, { opacity: 0, y: 32, scale: 0.94 })
    if (header) gsap.set(header, { opacity: 0.2, filter: 'blur(8px)' })
    if (connectors.length) gsap.set(connectors, { scaleX: 0, transformOrigin: 'left center' })
    const tl = gsap.timeline({
      scrollTrigger: {
        trigger: section,
        start: 'top top',
        end: '+=120%',
        pin: true,
        pinSpacing: true,
        scrub: 0.5,
        invalidateOnRefresh: true,
      },
    })
    if (header) tl.to(header, { opacity: 1, filter: 'blur(0px)', duration: 0.25, ease: 'power2.out' })
    cards.forEach((card, i) => {
      tl.to(card, { opacity: 1, y: 0, scale: 1, duration: 0.4, ease: 'expo.out' }, '+=0.05')
      if (i < connectors.length) {
        tl.to(connectors[i], { scaleX: 1, duration: 0.3, ease: 'expo.out' }, '-=0.15')
      }
    })
  }, { scope: containerRef })

  // Section 标题滚动驱动显现（scrub）：苹果官网标志性的大字"随滚动聚焦"，
  // 模糊 + 上移 + 淡入与滚动位置绑定，来回滚动可逆。
  // 完成点设在 top 78%（而非 58%）：页面底部的 section（如 CTA）滚动行程不足，
  // 58% 永远到不了，文字会卡在半透明+模糊态；78% 只需 16% 视口行程即可完全聚焦。
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!containerRef.current) return
    const q = gsap.utils.selector(containerRef.current)
    q('.scrub-reveal').forEach((el) => {
      gsap.fromTo(
        el,
        { opacity: 0.3, y: 24, filter: 'blur(4px)' },
        {
          opacity: 1,
          y: 0,
          filter: 'blur(0px)',
          ease: 'none',
          scrollTrigger: {
            trigger: el,
            start: 'top 94%',
            end: 'top 78%',
            scrub: 0.4,
            invalidateOnRefresh: true,
          },
        }
      )
    })
  }, { scope: containerRef })

  // 课程 Bento 卡片：按进入视口的批次 stagger 浮入（轻微缩放，苹果式"材质落位"）
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!containerRef.current) return
    const q = gsap.utils.selector(containerRef.current)
    const cards = q('.course-card')
    if (cards.length === 0) return
    gsap.set(cards, { opacity: 0, y: 28, scale: 0.97 })
    ScrollTrigger.batch(cards, {
      start: 'top 88%',
      once: true,
      onEnter: (batch) =>
        gsap.to(batch, { opacity: 1, y: 0, scale: 1, duration: 0.75, ease: 'expo.out', stagger: 0.08, clearProps: 'all' }),
    })
  }, { scope: containerRef })

  // 综合评分卡片整体浮入（数字滚动沿用下方 CountUp）
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!scoreRef.current) return
    gsap.fromTo(
      scoreRef.current,
      { opacity: 0, y: 24, scale: 0.97 },
      {
        opacity: 1,
        y: 0,
        scale: 1,
        duration: 0.8,
        ease: 'expo.out',
        scrollTrigger: { trigger: scoreRef.current, start: 'top 85%', once: true },
      }
    )
  }, { scope: containerRef })

  // Score counter animation
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!scoreRef.current) return
    const nums = scoreRef.current.querySelectorAll('.score-num')
    const targets = [70, 30, 100]
    nums.forEach((el, i) => {
      const target = targets[i] ?? 0
      el.textContent = '0%'
      const obj = { val: 0 }
      gsap.to(obj, {
        val: target,
        duration: 1.2,
        ease: 'power2.out',
        scrollTrigger: {
          trigger: scoreRef.current,
          start: 'top 80%',
          once: true,
        },
        onUpdate: () => {
          el.textContent = Math.round(obj.val) + '%'
        },
      })
    })
  }, { scope: scoreRef })

  // Hero exit on scroll (scrub) — §2.2 场景 1
  // 苹果式多层视差退场：标题走得最快，按钮最慢，右侧插画缩小下沉，
  // 滚动时各元素以不同速度分离，产生纵深。fromTo 显式声明起止态，
  // 避免 ScrollTrigger 把 entrance 的 from 态当基准导致回顶后卡在 opacity:0。
  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (!heroSectionRef.current) return
    const st = (end: string) => ({
      trigger: heroSectionRef.current,
      start: 'top top',
      end,
      scrub: true,
      invalidateOnRefresh: true,
    })
    gsap.fromTo(heroTitleRef.current, { y: 0, opacity: 1 }, { y: -90, opacity: 0, ease: 'none', scrollTrigger: st('+=70%') })
    gsap.fromTo(heroSubRef.current, { y: 0, opacity: 1 }, { y: -65, opacity: 0, ease: 'none', scrollTrigger: st('+=65%') })
    gsap.fromTo(heroDescRef.current, { y: 0, opacity: 1 }, { y: -45, opacity: 0, ease: 'none', scrollTrigger: st('+=60%') })
    gsap.fromTo(heroBtnsRef.current, { y: 0, opacity: 1 }, { y: -30, opacity: 0, ease: 'none', scrollTrigger: st('+=55%') })
    gsap.fromTo(heroVisualRef.current, { y: 0, opacity: 1, scale: 1 }, { y: 40, opacity: 0, scale: 0.94, ease: 'none', scrollTrigger: st('+=75%') })
    if (heroHintRef.current) {
      gsap.fromTo(heroHintRef.current, { opacity: 1 }, { opacity: 0, ease: 'none', scrollTrigger: st('+=12%') })
    }
  }, { scope: containerRef })

  // AI Tutor features stagger — §4.2
  useFeatureStagger(aiTutorFeaturesRef, containerRef)

  // Exam features stagger — §4.2
  useFeatureStagger(examFeaturesRef, containerRef)

  return (
    <div ref={containerRef}>
      <NavBar />

      {/* ===== Hero Section — Split: text left, visual right ===== */}
      <section
        ref={heroSectionRef}
        className="min-h-[100dvh] flex items-center px-6 pt-16 relative overflow-hidden"
        style={{ background: 'var(--color-bg)' }}
      >
        {/* Subtle gradient backdrop */}
        <div className="absolute inset-0 pointer-events-none brand-glow" />

        <div className="section-inner w-full grid grid-cols-1 lg:grid-cols-2 gap-12 lg:gap-16 items-center relative">
          {/* Left: Text */}
          <div>
            <h1
              ref={heroTitleRef}
              className="font-bold mb-4 brand-gradient-text"
              style={{
                fontSize: 'clamp(3.5rem, 8vw, 7rem)',
                letterSpacing: '-0.05em',
                lineHeight: 1.05,
                textWrap: 'balance',
              }}
            >
              智学星球
            </h1>
            <p
              ref={heroSubRef}
              className="mb-3 font-medium"
              style={{
                fontSize: 'clamp(1.15rem, 2.3vw, 1.6rem)',
                color: 'var(--color-text-secondary)',
                maxWidth: '580px',
              }}
            >
              并行多智能体对抗消幻觉 · 自助领域知识建库 · 8 维画像一人一策
            </p>
            <p
              ref={heroDescRef}
              className="mb-10"
              style={{
                color: 'var(--color-text-secondary)',
                fontSize: '18px',
                lineHeight: 1.65,
                maxWidth: '520px',
              }}
            >
              以「生成 → 并行质疑 → 局部补丁修正 → Python 硬规则放行」压降真实延迟至 12~18s，搭配 20 字前瞻安全流式风控、自助 MD/DOCX/PDF 质检建库与浏览器端隐私坐姿评测。
            </p>
            <div ref={heroBtnsRef} className="flex flex-col sm:flex-row items-start sm:items-center gap-4">
              <Link to="/login" className="btn-primary">
                开始个性化学习
                <ArrowRight size={16} />
              </Link>
              <Link to="/arena" className="link-arrow">
                双画像实时对比实验室
                <ChevronRight size={18} />
              </Link>
            </div>
          </div>

          {/* Right: Geometric visual with GSAP animations */}
          <div ref={heroVisualRef} className="hidden lg:flex items-center justify-center">
            <svg ref={svgRef} viewBox="0 0 400 400" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-full max-w-[380px]">
              {/* Large orbiting ring */}
              <circle cx="200" cy="200" r="160" stroke="var(--color-border-light)" strokeWidth="1" />
              <circle className="ring-dashed" cx="200" cy="200" r="110" stroke="var(--color-border-light)" strokeWidth="1" strokeDasharray="4 8" />
              {/* Central node */}
              <circle cx="200" cy="200" r="48" fill="rgba(86, 69, 212, 0.06)" stroke="var(--color-primary)" strokeWidth="1.5" />
              <circle className="center-glow" cx="200" cy="200" r="18" fill="var(--color-primary)" opacity="0.9" />
              {/* Satellite nodes */}
              <circle className="sat-1" cx="200" cy="40" r="10" fill="rgba(86, 69, 212, 0.15)" stroke="var(--color-primary)" strokeWidth="1" />
              <circle className="sat-2" cx="340" cy="240" r="10" fill="rgba(86, 69, 212, 0.15)" stroke="var(--color-primary)" strokeWidth="1" />
              <circle className="sat-3" cx="80" cy="300" r="10" fill="rgba(86, 69, 212, 0.15)" stroke="var(--color-primary)" strokeWidth="1" />
              {/* Connection lines */}
              <line x1="200" y1="152" x2="200" y2="50" stroke="var(--color-primary)" strokeWidth="0.8" opacity="0.3" />
              <line x1="240" y1="230" x2="330" y2="240" stroke="var(--color-primary)" strokeWidth="0.8" opacity="0.3" />
              <line x1="160" y1="230" x2="90" y2="300" stroke="var(--color-primary)" strokeWidth="0.8" opacity="0.3" />
              {/* Decorative small dots */}
              <circle cx="320" cy="100" r="4" fill="var(--color-primary)" opacity="0.15" />
              <circle cx="100" cy="140" r="3" fill="var(--color-primary)" opacity="0.12" />
              <circle cx="300" cy="340" r="3.5" fill="var(--color-primary)" opacity="0.12" />
              {/* Orbiting accent arc */}
              <path className="ring-arc" d="M 200 40 A 160 160 0 0 1 340 240" stroke="var(--color-primary)" strokeWidth="1.5" strokeLinecap="round" opacity="0.2" fill="none" />
            </svg>
          </div>
        </div>

        {/* Scroll hint — 随 Hero 退场一起淡出 */}
        <div ref={heroHintRef} className="scroll-hint absolute bottom-7 left-1/2 -translate-x-1/2">
          <span>向下滚动</span>
          <span className="scroll-hint-line" />
        </div>
      </section>

      {/* ===== How it works — Timeline (pin scroll narrative) ===== */}
      <section
        ref={timelineSectionRef}
        className="section-lg relative overflow-hidden"
        style={{ background: 'var(--color-surface-inverse)' }}
      >
        <div className="section-inner">
          <div className="steps-header text-center mb-16">
            <h2
              className="font-semibold mb-3"
              style={{
                fontSize: 'clamp(1.75rem, 4vw, 2.5rem)',
                color: 'var(--color-text-inverse)',
                letterSpacing: '-0.02em',
                textWrap: 'balance',
              }}
            >
              并行补丁对抗 · 可追溯防幻觉闭环
            </h2>
            <p style={{ color: 'var(--color-text-inverse-secondary)', fontSize: '17px', maxWidth: '480px', margin: '0 auto' }}>
              不靠动画遮掩延迟，用双维并行审查与句子级补丁替换兼顾速度与事实可靠性
            </p>
          </div>

          {/* Horizontal timeline: connected nodes */}
          <div className="flex flex-col md:flex-row items-center md:items-start justify-center gap-8 md:gap-0 relative">
            {steps.map((step, i) => {
              const Icon = step.icon
              return (
                <div key={i} className="flex flex-col md:flex-row items-center relative">
                  <div className="step-card flex flex-col items-center text-center max-w-[240px]">
                    <div
                      className="w-14 h-14 rounded-full flex items-center justify-center mb-4"
                      style={{ background: 'rgba(86, 69, 212, 0.2)', border: '2px solid rgba(86, 69, 212, 0.4)' }}
                    >
                      <Icon size={24} style={{ color: 'var(--color-primary)' }} />
                    </div>
                    <h3 className="text-base font-semibold mb-1.5" style={{ color: 'var(--color-text-inverse)' }}>{step.title}</h3>
                    <p className="text-sm leading-relaxed" style={{ color: 'var(--color-text-inverse-secondary)' }}>{step.desc}</p>
                  </div>
                  {/* Connector line */}
                  {i < steps.length - 1 && (
                    <div
                      className="connector-line hidden md:block w-24 lg:w-32 h-px mx-4 shrink-0"
                      style={{ background: 'rgba(86, 69, 212, 0.3)', marginTop: '28px' }}
                    />
                  )}
                </div>
              )
            })}
          </div>
        </div>
      </section>

      {/* ===== Courses Section — Bento Grid（灰底白卡，苹果式区块节奏） ===== */}
      <section id="courses" className="section-lg" style={{ background: 'var(--color-bg-secondary)' }}>
        <div className="section-inner">
          <div className="mb-14">
            <h2 className="section-title mb-3 scrub-reveal">
              8 门课程，从入门到前沿
            </h2>
            <p className="scrub-reveal" style={{ color: 'var(--color-text-secondary)', fontSize: '17px', maxWidth: '400px' }}>
              涵盖 Python 基础到大模型应用的完整 AI 学习路径
            </p>
          </div>

          {/* Bento-style grid: varied card sizes */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {courses.map((course, i) => {
              const Icon = course.icon
              const isWide = i < 2
              return (
                <div
                  key={i}
                  className={`group course-card surface-card card-lift rounded-[18px] p-6 ${isWide ? 'lg:col-span-2' : ''}`}
                  style={{ background: 'var(--color-bg)' }}
                >
                  <div className="flex items-start justify-between mb-4">
                    <div
                      className="w-11 h-11 rounded-xl flex items-center justify-center transition-transform duration-300 group-hover:scale-105 group-hover:rotate-6"
                      style={{ background: 'rgba(86, 69, 212, 0.08)' }}
                    >
                      <Icon size={22} style={{ color: 'var(--color-primary)' }} />
                    </div>
                    <span className="badge badge-muted">{course.level}</span>
                  </div>
                  <h3 className={`font-semibold mb-1.5 ${isWide ? 'text-base' : 'text-[15px]'}`} style={{ color: 'var(--color-text)' }}>{course.title}</h3>
                  <p className={`leading-relaxed ${isWide ? 'text-sm' : 'text-xs'}`} style={{ color: 'var(--color-text-secondary)' }}>{course.desc}</p>
                </div>
              )
            })}
          </div>
        </div>
      </section>

      {/* ===== AI Tutor Section — Split Layout（白底灰卡，与上下区块交替） ===== */}
      <section className="section-lg" style={{ background: 'var(--color-bg)' }}>
        <div className="section-inner">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-12 lg:gap-16 items-start">
            {/* Left: Heading — 桌面端 sticky，滚动右侧特性时标题停留（苹果式分栏叙事） */}
            <div className="lg:sticky lg:top-28">
              <h2 className="section-title mb-4 scrub-reveal">
                随时提问，即时解答
              </h2>
              <p className="scrub-reveal" style={{ color: 'var(--color-text-secondary)', fontSize: '17px', maxWidth: '400px', lineHeight: 1.7 }}>
                学习过程中随时向 AI 导师提问，获得针对性的讲解和学习建议。无论是课程中的难点，还是考前的重点梳理，AI 导师都能帮你搞定。
              </p>
            </div>

            {/* Right: Feature list */}
            <div ref={aiTutorFeaturesRef} className="space-y-4">
              {aiTutorFeatures.map((feat, i) => {
                const Icon = feat.icon
                return (
                  <div
                    key={i}
                    className="group feature-item surface-card card-hoverable flex gap-4 rounded-[18px] p-5"
                    style={{ background: 'var(--color-bg-secondary)' }}
                  >
                    <div
                      className="w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 transition-transform duration-300 group-hover:scale-105"
                      style={{ background: 'rgba(86, 69, 212, 0.08)' }}
                    >
                      <Icon size={20} style={{ color: 'var(--color-primary)' }} />
                    </div>
                    <div>
                      <h3 className="text-[15px] font-semibold mb-1" style={{ color: 'var(--color-text)' }}>{feat.title}</h3>
                      <p className="text-sm leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>{feat.desc}</p>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      </section>

      {/* ===== Exam System Section — Centered Showcase（灰底白卡） ===== */}
      <section className="section-lg relative overflow-hidden" style={{ background: 'var(--color-bg-secondary)' }}>
        {/* Subtle accent glow */}
        <div
          className="absolute top-0 left-1/2 -translate-x-1/2 w-[600px] h-[300px] pointer-events-none"
          style={{ background: 'radial-gradient(ellipse at center, rgba(86, 69, 212, 0.04), transparent 70%)' }}
        />

        <div className="section-inner relative">
          <div className="text-center mb-14">
            <h2 className="section-title mb-3 scrub-reveal">
              不只是做题，更是全面评估
            </h2>
            <p className="scrub-reveal" style={{ color: 'var(--color-text-secondary)', fontSize: '17px', maxWidth: '440px', margin: '0 auto' }}>
              融合坐姿检测与多维评分，让每次考试都成为了解自己的机会
            </p>
          </div>

          <div ref={examFeaturesRef} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {examFeatures.map((feat, i) => {
              const Icon = feat.icon
              return (
                <div
                  key={i}
                  className="group feature-item surface-card card-hoverable text-center rounded-[18px] p-6"
                  style={{ background: 'var(--color-bg)' }}
                >
                  <div
                    className="w-12 h-12 rounded-2xl flex items-center justify-center mx-auto mb-5 transition-transform duration-300 group-hover:scale-105"
                    style={{ background: 'rgba(86, 69, 212, 0.08)' }}
                  >
                    <Icon size={24} style={{ color: 'var(--color-primary)' }} />
                  </div>
                  <h3 className="text-[15px] font-semibold mb-1.5" style={{ color: 'var(--color-text)' }}>{feat.title}</h3>
                  <p className="text-sm leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>{feat.desc}</p>
                </div>
              )
            })}
          </div>

          {/* Score formula card */}
          <div className="mt-12 max-w-lg mx-auto" ref={scoreRef}>
            <div
              className="surface-card rounded-[18px] p-6"
              style={{
                background: 'var(--color-bg)',
              }}
            >
              <p className="text-xs font-medium mb-4" style={{ color: 'var(--color-text-muted)' }}>综合评分公式</p>
              <div className="flex items-center gap-3">
                <div className="flex-1 text-center px-3 py-3 rounded-xl" style={{ background: 'var(--color-bg-secondary)' }}>
                  <p className="text-xs mb-1" style={{ color: 'var(--color-text-secondary)' }}>考试成绩</p>
                  <p className="score-num text-xl font-bold" style={{ color: 'var(--color-primary)' }}>70%</p>
                </div>
                <span className="text-sm font-medium" style={{ color: 'var(--color-text-muted)' }}>+</span>
                <div className="flex-1 text-center px-3 py-3 rounded-xl" style={{ background: 'var(--color-bg-secondary)' }}>
                  <p className="text-xs mb-1" style={{ color: 'var(--color-text-secondary)' }}>坐姿分数</p>
                  <p className="score-num text-xl font-bold" style={{ color: 'var(--color-primary)' }}>30%</p>
                </div>
                <span className="text-sm font-medium" style={{ color: 'var(--color-text-muted)' }}>=</span>
                <div
                  className="flex-1 text-center px-3 py-3 rounded-xl"
                  style={{ background: 'var(--color-primary)' }}
                >
                  <p className="text-xs mb-1" style={{ color: 'rgba(255,255,255,0.7)' }}>综合评分</p>
                  <p className="score-num text-xl font-bold text-white">100%</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ===== CTA Section ===== */}
      <section
        className="section-lg relative overflow-hidden"
        style={{ background: 'var(--color-surface-inverse)' }}
      >
        {/* Gradient accent */}
        <div
          className="absolute inset-0 pointer-events-none"
          style={{
            background: 'radial-gradient(ellipse 60% 50% at 50% 100%, rgba(86, 69, 212, 0.15), transparent)',
          }}
        />

        <div className="max-w-2xl mx-auto text-center px-6 relative">
          <h2
            className="scrub-reveal font-semibold mb-4"
            style={{
              fontSize: 'clamp(1.75rem, 4vw, 2.5rem)',
              color: 'var(--color-text-inverse)',
              letterSpacing: '-0.02em',
              textWrap: 'balance',
            }}
          >
            开始你的个性化学习之旅
          </h2>
          <p className="mb-8" style={{ color: 'var(--color-text-inverse)', fontSize: '17px', maxWidth: '400px', margin: '0 auto 2rem' }}>
            让 AI 为你量身定制学习方案，高效掌握人工智能知识
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link to="/login" className="btn-inverse">
              开始个性化学习
              <ArrowRight size={16} />
            </Link>
            <Link to="/arena" className="inline-flex items-center gap-1.5 text-sm font-medium px-5 py-3 rounded-full border" style={{ borderColor: 'rgba(255,255,255,0.28)', color: 'var(--color-text-inverse)' }}>
              进入双画像对比实验室
              <ChevronRight size={16} />
            </Link>
          </div>
        </div>
      </section>

      {/* ===== Footer ===== */}
      <footer
        className="border-t px-6 py-5"
        style={{ background: 'var(--color-bg)', borderColor: 'var(--color-border-light)' }}
      >
        <div className="max-w-[1080px] mx-auto flex flex-col md:flex-row items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm">
            <Zap size={14} style={{ color: 'var(--color-primary)' }} />
            <span className="font-medium" style={{ color: 'var(--color-text)' }}>智学星球</span>
          </div>
        </div>
      </footer>
    </div>
  )
}
