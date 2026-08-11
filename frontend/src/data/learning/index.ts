/** 学习中心课程数据索引 */
import aiBasics from './ai-basics.json'
import aiEngineering from './ai-engineering.json'
import pythonBasics from './python-basics.json'
import dataStructures from './data-structures.json'
import machineLearning from './machine-learning.json'
import deepLearning from './deep-learning.json'
import nlp from './nlp.json'
import computerVision from './computer-vision.json'
import recommendSearch from './recommend-search.json'

export interface Lesson {
  id: string
  title: string
  description: string
  source: string
  url: string
  duration: string
  level: string
  type: string
  content: string
}

export interface Course {
  id: string
  title: string
  description: string
  lessons: Lesson[]
}

const courses: Record<string, Course> = {
  'ai-basics': aiBasics as Course,
  'ai-engineering': aiEngineering as Course,
  'python-basics': pythonBasics as Course,
  'data-structures': dataStructures as Course,
  'machine-learning': machineLearning as Course,
  'deep-learning': deepLearning as Course,
  'nlp': nlp as Course,
  'computer-vision': computerVision as Course,
  'recommend-search': recommendSearch as Course,
}

export function getCourse(courseId: string): Course | undefined {
  return courses[courseId]
}

export function getLesson(courseId: string, lessonId: string): { course: Course; lesson: Lesson } | undefined {
  const course = courses[courseId]
  if (!course) return undefined
  const lesson = course.lessons.find((l) => l.id === lessonId)
  if (!lesson) return undefined
  return { course, lesson }
}

export function getAllCourses(): Course[] {
  return Object.values(courses)
}

export default courses
