import { useEffect, useRef, useState } from 'react'
import introAnimation from '../assets/intro-animation.mp4'

interface SplashScreenProps {
  onComplete: () => void
  onSkip: () => void
}

export function SplashScreen({ onComplete, onSkip }: SplashScreenProps) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [blockedAutoplay, setBlockedAutoplay] = useState(false)

  useEffect(() => {
    const video = videoRef.current
    if (!video) return
    const attemptPlay = async () => {
      try {
        await video.play()
        setBlockedAutoplay(false)
      } catch {
        setBlockedAutoplay(true)
      }
    }
    void attemptPlay()
  }, [])

  return (
    <div className='splash-overlay'>
      <div className='splash-card'>
        <video
          ref={videoRef}
          className='splash-video'
          src={introAnimation}
          autoPlay
          playsInline
          preload='auto'
          onEnded={onComplete}
        />
        <div className='splash-actions'>
          {blockedAutoplay ? (
            <button
              onClick={() => {
                void videoRef.current?.play()
                setBlockedAutoplay(false)
              }}
            >
              Play Intro
            </button>
          ) : null}
          <button onClick={onSkip}>Skip Intro</button>
        </div>
      </div>
    </div>
  )
}
