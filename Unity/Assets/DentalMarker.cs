using UnityEngine;
#if DENTAVERSE_VUFORIA
using Vuforia;
#endif

[RequireComponent(typeof(DentalDisplay))]
public sealed class DentalMarker : MonoBehaviour
{
#if DENTAVERSE_VUFORIA
    ImageTargetBehaviour target;
    DentalDisplay display;

    void Awake()
    {
        if (!FindObjectOfType<VuforiaBehaviour>()) return; // Desktop preview has no ARCamera.
        display = GetComponent<DentalDisplay>();
        display.UseMarker(transform, false);
        VuforiaApplication.Instance.OnVuforiaStarted += CreateTarget;
    }

    void CreateTarget()
    {
        var texture = Resources.Load<Texture2D>("DentaTarget");
        target = VuforiaBehaviour.Instance.ObserverFactory.CreateImageTarget(texture, .15f, "DentaTarget");
        if (!target) { Debug.LogError("Image target creation failed"); return; }
        target.OnTargetStatusChanged += Changed;
        Changed(target, target.TargetStatus);
    }

    void Changed(ObserverBehaviour observer, TargetStatus status)
    {
        display.UseMarker(observer.transform, status.Status == Status.TRACKED);
    }

    void OnDestroy()
    {
        if (!display) return;
        VuforiaApplication.Instance.OnVuforiaStarted -= CreateTarget;
        if (target) target.OnTargetStatusChanged -= Changed;
    }
#endif
}
