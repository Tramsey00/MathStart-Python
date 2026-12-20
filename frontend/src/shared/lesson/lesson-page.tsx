import { useMemo } from 'react';
import { Brand } from '../ui/brand';
import { useSiteTheme } from '../ui/use-site-theme';
import { materialSubjectLabel } from '../routing/material-subjects.mjs';
import { LessonPageShell } from './lesson-shell';
import { LessonContents, LessonHeading, LessonNavigation } from './lesson-components';
import { LessonSource } from './source-renderer';
import { LessonBookmark } from '../../features/notes/lesson-bookmark';
import { useLessonBank, LessonPractice, practiceSection } from '../../features/lesson-practice/lesson-practice';
import type { LessonDocument, LessonTopic } from './lesson-types';

export interface LessonPageNavigation {
  previous: (LessonTopic & { url: string; boundary?: 'section' }) | null;
  next: (LessonTopic & { url: string; boundary?: 'section' }) | null;
}
/** Shared composition. Subject matter lives entirely in the versioned document. */
export function LessonPage({ document: lesson, navigation, gradeLinks, section, path }: {
  document: LessonDocument; navigation: LessonPageNavigation; gradeLinks: readonly { title: string; href: string }[]; section?: { title: string; href: string }; path?: string;
}) {
  const [dark, setDark] = useSiteTheme();
  const catalogueHref = `/materials?grade=${lesson.grade}&subject=${lesson.subject}`;
  const { result, reload } = useLessonBank(path ? lesson.slug : undefined);
  const sectionId = lesson.sections.some(s => s.id === practiceSection.id) ? 'lesson-practice' : practiceSection.id;
  const hasPractice = result?.state === 'ready' ? result.available : Boolean(result);
  const sections = useMemo(() => hasPractice ? [...lesson.sections, { ...practiceSection, id: sectionId }] : lesson.sections,
    [hasPractice, lesson.sections, sectionId]);
  return <LessonPageShell brand={<Brand/>} contents={<LessonContents bookmark={path && <LessonBookmark slug={lesson.slug} path={path}/>}
    sections={sections} title={lesson.title} catalogueHref={section?.href ?? catalogueHref}/>}
    catalogueHref="/materials" materialsHref="/materials" accountHref="/account/" gradeLinks={gradeLinks}
    dark={dark} onTheme={() => setDark(value => !value)}>
    <LessonHeading
      breadcrumbs={[{ label: lesson.grade.replace('-klass', ' класс'), href: `/materials?grade=${lesson.grade}` },
      { label: materialSubjectLabel(lesson.subject), href: catalogueHref }, { label: section?.title ?? lesson.section }]} title={lesson.title} subtitle={lesson.subtitle}/>
    <noscript><p>Для изменения графика и управления содержанием включите JavaScript. Все объяснения и решения доступны ниже.</p></noscript>
    {lesson.sections.map(section => <section className="lesson-section" id={section.id} key={section.id} tabIndex={-1}>
      <h2>{section.title}</h2><LessonSource nodes={section.nodes}/>
    </section>)}
    {hasPractice && result && path && <LessonPractice key={lesson.slug} slug={lesson.slug} path={path}
      sectionId={sectionId} result={result} reload={reload}/>}
    <LessonNavigation previous={navigation.previous} next={navigation.next} href={topic => (topic as LessonTopic & { url: string; boundary?: 'section' }).url} catalogueHref={section?.href ?? catalogueHref}/>
  </LessonPageShell>;
}
