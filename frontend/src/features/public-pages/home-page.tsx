import { useEffect, useRef, useState } from 'react';
import { useCatalogue } from './catalogue-context';
import { HomeMaterialsLink } from './home-materials-link';
import { OrbitShell } from './orbit-shell';

import { OrbitGeometry } from './orbit-geometry';

function OrbitArtwork({ paused, onToggle }: { paused: boolean; onToggle: () => void }) {
    return <button type="button" className="orbit-artwork orbit-artwork-control" onClick={onToggle}
        aria-label={paused ? 'Продолжить движение спирали' : 'Остановить движение спирали'} aria-pressed={paused}>
        <OrbitGeometry />
    </button>;
}

export function HomePage() {
    const catalogue = useCatalogue(), hero = useRef<HTMLElement>(null);
    const [paused, setPaused] = useState(false), [offscreen, setOffscreen] = useState(false);
    useEffect(() => {
        // Remember only an explicit pause. A normal first visit starts animated.
        try { setPaused(localStorage.getItem('mathstart-orbit-paused') === 'true'); } catch {/* Optional storage. */ }
        const element = hero.current; if (!element || !window.IntersectionObserver) return;
        let visible = true;
        const observer = new IntersectionObserver(([entry]) => { if (!entry) return; visible = entry.isIntersecting; setOffscreen(!visible || document.hidden); }); observer.observe(element);
        const visibility = () => setOffscreen(!visible || document.hidden); document.addEventListener('visibilitychange', visibility);
        return () => { observer.disconnect(); document.removeEventListener('visibilitychange', visibility); };
    }, []);
    function toggleMotion() { const next = !paused; setPaused(next); try { localStorage.setItem('mathstart-orbit-paused', String(next)); } catch {/* Optional storage. */ } }
    return <OrbitShell mainId="home-main" grades={catalogue.grades.map(g => ({ title: g.title, href: '/materials?grade=' + encodeURIComponent(g.slug) }))}>
        <main id="home-main" className="orbit-home" tabIndex={-1}>
            <div className="orbit-light" aria-hidden="true" />
            <section ref={hero} className="orbit-hero" aria-labelledby="home-title" data-paused={paused || offscreen}>
                <div className="orbit-copy"><h1 id="home-title">Разобраться в математике.<br />Тема за темой</h1>
                    <p>Математика для 5–10 классов.<br />Теория, практика и разбор ошибок с ИИ.</p>
                    <HomeMaterialsLink />
                </div>

                <OrbitArtwork paused={paused} onToggle={toggleMotion} />
                <section className="orbit-story" aria-labelledby="home-story-title">
                    <h2 id="home-story-title">Есть тема —<br />будет понимание.</h2>
                    <div>
                        <p>Вспомните правило, разберите пример и проверьте себя на практике.</p>
                        <p>Ответ не сходится? Покажите ход решения <strong>ИИ‑помощнику</strong>. Он поможет найти ошибку и понять, как её исправить.</p>
                        <p>После входа доступны разбор в поддерживаемых заданиях, диагностика знаний и персональные тренировки.</p>
                    </div>
                </section>

            </section>
        </main>
    </OrbitShell>;
}
