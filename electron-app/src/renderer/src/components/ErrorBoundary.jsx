import React from 'react'

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }

  componentDidCatch(error, info) {
    console.error('ErrorBoundary caught:', error, info)
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="error-boundary fade-in">
          <h2>出现错误</h2>
          <p className="text-sm text-muted">{this.state.error?.message || '未知错误'}</p>
          <button className="btn btn-primary" onClick={() => { this.setState({ hasError: false, error: null }); window.location.hash = '#/' }}>
            返回首页
          </button>
        </div>
      )
    }
    return this.props.children
  }
}
