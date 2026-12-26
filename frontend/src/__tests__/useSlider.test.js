import { effectScope } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { useSlider } from '../components/player/useSlider'

afterEach(() => vi.unstubAllGlobals())

it('commits only the initiating touch when capture fails and cleans up on disposal', () => {
  vi.stubGlobal('window', new EventTarget())
  const scope = effectScope()
  const emit = vi.fn()
  const slider = scope.run(() => useSlider({ max: 60, modelValue: 0 }, emit))
  slider.track.value = {
    getBoundingClientRect: () => ({ left: 10, width: 100 }),
    setPointerCapture() {
      throw new Error('Pointer capture refused')
    },
  }
  const touch = { button: 0, pointerId: 1, clientX: 85 }
  const release = (pointerId) =>
    window.dispatchEvent(Object.assign(new Event('pointerup'), { pointerId }))

  slider.onDown(touch)
  release(2)
  expect(slider.dragging.value).toBe(true)
  release(1)
  expect(emit).toHaveBeenLastCalledWith('commit', 45)
  expect(slider.dragging.value).toBe(false)

  slider.onDown(touch)
  emit.mockClear()
  scope.stop()
  release(1)
  expect(emit).not.toHaveBeenCalled()
})
