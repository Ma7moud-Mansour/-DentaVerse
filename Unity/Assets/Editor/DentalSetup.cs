using System;
using System.IO;
using UnityEngine;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine.SceneManagement;

public static class DentalSetup
{
    const string ScenePath = "Assets/DentaVerse.unity";
    const string TargetPath = "Assets/Resources/DentaTarget.png";

    [MenuItem("DentaVerse/Sync dental assets")]
    public static void Sync()
    {
        string source = Path.GetFullPath(Path.Combine(Application.dataPath, "../../frontend/public/models"));
        const string dest = "Assets/Resources/Teeth";
        Directory.CreateDirectory(dest);
        foreach (var path in Directory.GetFiles(source, "*.glb", SearchOption.AllDirectories))
        {
            var copy = Path.Combine(dest, Path.GetFileName(path));
            if (!File.Exists(copy) || File.GetLastWriteTimeUtc(path) != File.GetLastWriteTimeUtc(copy))
                File.Copy(path, copy, true);
        }
        AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
    }

    // Asymmetric high-contrast corner pattern for runtime instant image targeting.
    static void Target()
    {
        if (File.Exists(TargetPath)) return;
        var image = new Texture2D(1024,1024,TextureFormat.RGB24,false);
        var rng = new System.Random(484);
        var pixels = new Color32[1024*1024];
        for (int i=0;i<pixels.Length;i++) pixels[i]=new Color32(255,253,244,255);
        Color32[] ink = { new Color32(12,47,41,255), new Color32(176,59,24,255), new Color32(43,105,108,255) };
        for (int i=0;i<185;i++)
        {
            int w=rng.Next(15,145), h=rng.Next(15,132);
            int x=rng.Next(12,1012-w), y=rng.Next(12,1012-h);
            int shape=rng.Next(4);
            var color=ink[rng.Next(ink.Length)];
            for (int j=0;j<h;j++) for (int k=0;k<w;k++)
            {
                if (shape==1 && k*h>j*w || shape==2 && k*h+j*w>w*h ||
                    shape==3 && k>8 && j>8 && k<w-8 && j<h-8) continue;
                pixels[(y+j)*1024+x+k]=color;
            }
        }
        image.SetPixels32(pixels);
        image.Apply();
        File.WriteAllBytes(TargetPath, image.EncodeToPNG());
        UnityEngine.Object.DestroyImmediate(image);
        AssetDatabase.ImportAsset(TargetPath);
        var importer=(TextureImporter)AssetImporter.GetAtPath(TargetPath);
        importer.isReadable=true;
        importer.mipmapEnabled=false;
        importer.textureCompression=TextureImporterCompression.Uncompressed;
        importer.SaveAndReimport();
    }

    public static void Create()
    {
        Sync();
        Target();
        if (!File.Exists(ScenePath))
        {
            var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
            var camera=new GameObject("Dental Camera",typeof(Camera)).GetComponent<Camera>();
            camera.tag="MainCamera";
            camera.transform.position=new Vector3(0,0,-2.6f);
            camera.clearFlags=CameraClearFlags.SolidColor;
            camera.backgroundColor=new Color(.035f,.12f,.11f);
            camera.nearClipPlane=.01f;
            var light=new GameObject("Key",typeof(Light)).GetComponent<Light>();
            light.type=LightType.Directional;
            light.transform.rotation=Quaternion.Euler(28,-35,0);
            light.intensity=1.25f;
            new GameObject("DentaVerse",typeof(DentalDisplay),typeof(DentalMarker));
            if (!EditorSceneManager.SaveScene(scene,ScenePath)) throw new Exception("Scene save failed");
            EditorBuildSettings.scenes=new[]{new EditorBuildSettingsScene(ScenePath,true)};
        }
        Verify();
    }

    [MenuItem("DentaVerse/Verify imported specimens")]
    public static void Verify()
    {
        var models=Resources.LoadAll<GameObject>("Teeth");
        if (models.Length!=8) throw new Exception($"Expected eight specimens, found {models.Length}");
        foreach (var model in models)
        {
            var root=DentalDisplay.Prepare(model);
            var parts=root.GetComponentsInChildren<Renderer>();
            var bounds=parts[0].bounds;
            foreach(var part in parts)
            {
                if (!part.sharedMaterial || !part.GetComponent<MeshFilter>().sharedMesh)
                    throw new Exception("Missing geometry or material on "+model.name);
                bounds.Encapsulate(part.bounds);
            }
            if (Mathf.Abs(bounds.size.y-1f)>.001f || bounds.center.magnitude>.001f)
                throw new Exception("Bad normalization on "+model.name);
            if (model.name == "Tooth_36")
            {
                foreach (var layer in new[] { "enamel", "dentin", "pulp", "surface" })
                {
                    DentalDisplay.ApplyLayer(parts, layer);
                    if (Array.FindAll(parts, r => r.enabled).Length != (layer == "surface" ? 2 : 1))
                        throw new Exception("Missing tissue for " + layer);
                }
                if (Array.Find(parts, r => r.name == "T36_Enamel").bounds.center.y <= 0)
                    throw new Exception("Inverted molar");
            }
            Debug.Log("Checked specimen "+model.name+" "+bounds);
            UnityEngine.Object.DestroyImmediate(root);
        }
        var target=Resources.Load<Texture2D>("DentaTarget");
        if (!target || !target.isReadable) throw new Exception("Missing readable marker");
        Debug.Log("Dental checks passed");
    }
}
