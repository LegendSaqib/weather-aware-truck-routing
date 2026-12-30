import { Component } from 'react'

/** Shows a way back instead of an empty page when a component fails to render. */
export default class ErrorBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="crash" role="alert">
        <h1>Something went wrong</h1>
        <p>The page could not be shown. Reload it and enter your trip again.</p>
        <button type="button" className="primary" onClick={() => window.location.reload()}>Reload</button>
      </div>
    )
  }
}
